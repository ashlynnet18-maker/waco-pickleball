from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import ClaimForm, CodeForm, ScoreForm
from .models import Division, Game
from .scheduling import next_playoff, regular_schedule, standings


def home(request):
    form = CodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        code = form.cleaned_data['code'].upper()
        division = Division.objects.filter(Q(join_code=code) | Q(spectator_code=code)).first()
        if division:
            grants = request.session.get('division_access', {})
            if code == division.join_code and (
                str(division.pk) not in grants or grants[str(division.pk)] == 'watch'
            ):
                grants[str(division.pk)] = 'join'
            else:
                grants.setdefault(str(division.pk), 'watch')
            request.session['division_access'] = grants
            return redirect('division', pk=division.pk)
        form.add_error('code', 'We could not find that code. Check it and try again.')
    return render(request, 'home.html', {'form': form})


def access(request, division):
    if request.user.is_active and request.user.is_staff:
        return 'organizer'
    role = request.session.get('division_access', {}).get(str(division.pk))
    if role is None:
        raise PermissionDenied
    return role


@staff_member_required
def organizer(request):
    return render(request, 'organizer.html', {'divisions': Division.objects.order_by('name')})


def division_page(request, pk):
    division = get_object_or_404(Division, pk=pk)
    role = access(request, division)
    form = ClaimForm(request.POST or None)
    if request.method == 'POST':
        if role != 'join':
            raise PermissionDenied
        if form.is_valid():
            entry = division.entries.filter(claim_code=form.cleaned_data['code'].upper()).first()
            if entry:
                grants = request.session['division_access']
                grants[str(pk)] = entry.pk
                request.session['division_access'] = grants
                return redirect('division', pk=pk)
            form.add_error('code', 'That roster PIN does not match this division.')

    entries = list(division.entries.all())
    games = list(Game.objects.filter(session__division=division).select_related(
        'session', 'a', 'b', 'a_partner', 'b_partner'
    ))
    now = timezone.now()
    for game in games:
        game.can_score = role == 'organizer' or (game.score_a is None and
            role in game.participants and score_window(game, now)
        )
    finals = [game for game in games if game.stage]
    finalists = {entry_id for game in finals for entry_id in game.participants}
    assigned_entry = next((entry for entry in entries if entry.pk == role), None)
    champion = None
    if finals and not division.scramble:
        last_stage = [g for g in finals if g.stage == finals[-1].stage]
        final_stage_number = (division.advance_count - 1).bit_length()
        if len(last_stage) == 1 and finals[-1].stage == final_stage_number:
            final = last_stage[0]
            if final.score_a is not None:
                champion = final.a if final.score_a > final.score_b else final.b
    return render(request, 'division.html', {
        'division': division, 'role': role, 'claim_form': form, 'games': games,
        'entries': entries, 'assigned_entry': assigned_entry, 'champion': champion,
        'my_games': [g for g in games if role in g.participants],
        'regular_rows': standings(entries, (g for g in games if not g.stage), division.rank_by_points),
        'final_rows': standings([e for e in entries if e.pk in finalists], finals, division.rank_by_points),
    })


def score_window(game, now):
    return game.starts <= now and timezone.localdate(game.starts) == timezone.localdate(now)


@transaction.atomic
def score(request, pk):
    division = get_object_or_404(
        Division.objects.select_for_update(of=('self',)), sessions__matches__pk=pk
    )
    game = get_object_or_404(Game.objects.select_related('session__division'), pk=pk)
    role = access(request, division)
    if role != 'organizer' and (role not in game.participants or not score_window(game, timezone.now())):
        raise PermissionDenied
    if role != 'organizer' and game.score_a is not None:
        messages.info(request, 'A score is already recorded. Ask an organizer to correct it.')
        return redirect('division', pk=division.pk)
    if Game.objects.filter(session__division=division, stage__gt=game.stage).exists():
        messages.error(request, 'Later rounds already depend on this result. Reset playoffs before correcting it.')
        return redirect('division', pk=division.pk)
    form = ScoreForm(request.POST or None, game=game,
                     initial={'score_a': game.score_a, 'score_b': game.score_b})
    if request.method == 'POST' and form.is_valid():
        game.score_a = form.cleaned_data['score_a']
        game.score_b = form.cleaned_data['score_b']
        game.updated_by = request.user if request.user.is_authenticated else None
        game.save(update_fields=['score_a', 'score_b', 'updated_by'])
        messages.success(request, 'Final score saved.')
        return redirect('division', pk=division.pk)
    return render(request, 'score.html', {'game': game, 'division': division, 'form': form})


@staff_member_required
@require_POST
@transaction.atomic
def schedule(request, pk):
    division = get_object_or_404(Division.objects.select_for_update(), pk=pk)
    query = Game.objects.filter(session__division=division)
    games = list(query.select_related('a', 'b', 'session'))
    action = request.POST.get('action')
    try:
        if action == 'regular':
            if games:
                raise ValidationError('This division already has a schedule.')
            Game.objects.bulk_create(regular_schedule(division))
            messages.success(request, 'Regular schedule generated.')
        elif action == 'advance':
            Game.objects.bulk_create(next_playoff(division, games))
            messages.success(request, 'Playoff round scheduled.')
        elif action == 'reset_finals':
            if query.filter(stage__gt=0, score_a__isnull=False).exists():
                raise ValidationError('Playoffs with recorded scores require a database administrator to reset.')
            query.filter(stage__gt=0).delete()
            messages.success(request, 'Unscored playoffs cleared.')
        elif action == 'clear':
            if query.filter(score_a__isnull=False).exists():
                raise ValidationError('A schedule with recorded scores cannot be cleared.')
            query.delete()
            messages.success(request, 'Unscored schedule cleared. Setup can now be edited.')
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
    return redirect('division', pk=pk)
