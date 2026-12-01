from collections import Counter
from datetime import timedelta
from itertools import combinations

from django.core.exceptions import ValidationError

from .models import Game


def fixed_matches(entries, games, offset):
    count = len(entries)
    if count % 2:
        if games % 2:
            raise ValidationError('An odd number of teams needs an even games-per-team target.')
        # Each cyclic distance gives every team two games.
        steps = [1 + i % (count // 2) for i in range(offset // 2, (offset + games) // 2)]
        return [(entries[i], entries[(i + step) % count], None, None)
                for step in steps for i in range(count)]

    circle = list(entries)
    rounds = []
    for _ in range(count - 1):
        rounds.append(list(zip(circle[:count // 2], reversed(circle[count // 2:]))))
        circle = [circle[0], circle[-1], *circle[1:-1]]
    return [(a, b, None, None)
            for i in range(offset, offset + games)
            for a, b in rounds[i % len(rounds)]]


def scramble_matches(entries, usage, partners, limit=None):
    pairs = list(combinations(entries, 2))
    matches = []
    while len(matches) < limit if limit is not None else any(not partners[pair] for pair in pairs):
        first = min(pairs, key=lambda p: (partners[p], sum(usage[x] for x in p)))
        second = min(
            (pair for pair in pairs if not set(first).intersection(pair)),
            key=lambda p: (partners[p], sum(usage[x] for x in p)),
        )
        a, ap = first
        b, bp = second
        matches.append((a, b, ap, bp))
        partners.update((first, second))
        usage.update((a, ap, b, bp))
    return matches


def pack_games(session, matches, stage=0, starts=None):
    moment = starts or session.starts
    duration = timedelta(minutes=session.game_minutes)
    if not matches:
        return []

    overlaps = Game.objects.exclude(session__division=session.division).filter(
        starts__lt=session.ends,
        session__ends__gt=moment,
        court__gte=session.first_court,
        court__lt=session.first_court + session.courts,
    ).select_related('session__division')
    # An empty location refers to the center's default courts.
    location = session.division.location.strip().casefold()
    reservations = [
        (g.court, g.starts, g.starts + timedelta(minutes=g.session.game_minutes))
        for g in overlaps if g.session.division.location.strip().casefold() == location
    ]
    scheduled = []
    pending = list(matches)
    while pending and moment + duration <= session.ends:
        occupied = set()
        for court in range(session.first_court, session.first_court + session.courts):
            if any(court == c and moment < end and start < moment + duration
                   for c, start, end in reservations):
                continue
            for index, match in enumerate(pending):
                participants = set(match) - {None}
                if occupied.isdisjoint(participants):
                    a, b, ap, bp = pending.pop(index)
                    occupied.update(participants)
                    scheduled.append(Game(
                        session=session, starts=moment, court=court, stage=stage,
                        round_number=(moment - session.starts) // duration + 1,
                        a=a, b=b, a_partner=ap, b_partner=bp,
                    ))
                    break
        moment += duration
    if pending:
        raise ValidationError(
            f'{session} has insufficient court time for {len(pending)} remaining games. '
            'Extend the session, add courts, or lower the game target.'
        )
    return scheduled


def regular_schedule(division):
    entries = list(division.entries.all())
    sessions = list(division.sessions.filter(finals=False))
    minimum = 4 if division.scramble else 2
    if len(entries) < minimum or len(entries) != division.roster_size:
        raise ValidationError(f'Enter exactly the configured roster size, with at least {minimum} entries.')
    if any(bool(entry.partner) == division.scramble for entry in entries):
        raise ValidationError('Enter one player per scramble entry and two players per fixed team.')
    names = [name.strip().casefold() for entry in entries
             for name in (entry.name, entry.partner) if name.strip()]
    if len(names) != len(set(names)):
        raise ValidationError('Each player must appear once. Distinguish players who share a name.')
    if not sessions:
        raise ValidationError('Add at least one regular session.')
    previous_end = None
    usage, partners, offset = Counter(), Counter(), 0
    games = []
    for session in sessions:
        session.full_clean()
        if previous_end and session.starts < previous_end:
            raise ValidationError('Sessions in this division cannot overlap.')
        previous_end = session.ends
        if division.scramble:
            matchups = scramble_matches(entries, usage, partners, session.games)
        else:
            matchups = fixed_matches(entries, session.games, offset)
            offset += session.games
        games.extend(pack_games(session, matchups))
    if division.scramble:
        if any(not partners[pair] for pair in combinations(entries, 2)):
            raise ValidationError('Add scramble matches so each player partners with every other player.')
    elif offset < len(entries) - 1:
        raise ValidationError(f'Schedule at least {len(entries) - 1} games per team across the regular sessions.')
    return games


def standings(entries, scored_games, rank_by_points):
    rows = {entry.pk: {'entry': entry, 'wins': 0, 'losses': 0, 'points': 0, 'diff': 0}
            for entry in entries}
    for game in scored_games:
        if game.score_a is None or game.score_b is None:
            continue
        for ids, scored, allowed in (
            ((game.a_id, game.a_partner_id), game.score_a, game.score_b),
            ((game.b_id, game.b_partner_id), game.score_b, game.score_a),
        ):
            for entry_id in filter(None, ids):
                row = rows[entry_id]
                row['wins' if scored > allowed else 'losses'] += 1
                row['points'] += scored
                row['diff'] += scored - allowed

    def ranking(row):
        if rank_by_points:
            return -row['points'], -row['diff'], -row['wins'], row['losses']
        return -row['wins'], row['losses'], -row['points'], -row['diff']

    results = sorted(rows.values(), key=lambda row: (*ranking(row), row['entry'].pk))
    previous = None
    for position, row in enumerate(results, 1):
        key = ranking(row)
        if key != previous:
            rank = position
        row['rank'] = rank
        previous = key
    return results


def next_playoff(division, games):
    regular = [game for game in games if not game.stage]
    finals = [game for game in games if game.stage]
    if not regular or not division.advance_count:
        raise ValidationError('Generate the regular schedule and select how many entries advance.')
    if any(game.score_a is None for game in games):
        raise ValidationError('Enter all scheduled scores before advancing.')
    seeds = [r['entry'] for r in standings(division.entries.all(), regular, division.rank_by_points)]
    seeds = seeds[:division.advance_count]
    if len(seeds) != division.advance_count or (division.scramble and len(seeds) < 4):
        raise ValidationError('Finals need enough qualifiers. Scramble finals require at least four players.')
    session = division.sessions.filter(finals=True).first()
    if not session:
        raise ValidationError('Add a session reserved for playoffs.')
    session.full_clean()
    latest_regular_end = max(game.session.ends for game in regular)
    if session.starts < latest_regular_end:
        raise ValidationError('The playoff session must start after the regular sessions.')
    if not finals:
        if division.scramble:
            matches = scramble_matches(seeds, Counter(), Counter())
        else:
            match_seeds = {
                2: [(0, 1)],
                4: [(0, 3), (1, 2)],
                6: [(2, 5), (3, 4)],
                8: [(0, 7), (3, 4), (1, 6), (2, 5)],
            }
            matches = [(seeds[a], seeds[b], None, None) for a, b in match_seeds[len(seeds)]]
        return pack_games(session, matches, stage=1)

    stage = max(game.stage for game in finals)
    last_round = [game for game in finals if game.stage == stage]
    if division.scramble or len(last_round) == 1:
        raise ValidationError('The finals are complete.')
    winners = [game.a if game.score_a > game.score_b else game.b for game in last_round]
    if len(seeds) == 6 and stage == 1:
        winners = [seeds[0], winners[1], seeds[1], winners[0]]
    matches = [(a, b, None, None) for a, b in zip(winners[::2], winners[1::2])]
    starts = max(game.starts for game in last_round) + timedelta(minutes=session.game_minutes)
    return pack_games(session, matches, stage=stage + 1, starts=starts)
