from datetime import datetime, time, timedelta

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from leagues.models import Division, Entry, Game, Session
from leagues.scheduling import regular_schedule


class Command(BaseCommand):
    help = 'Create a sample four-week league and the Pickleball Organizers group.'

    @transaction.atomic
    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name='Pickleball Organizers')
        group.permissions.add(*Permission.objects.filter(
            content_type__app_label='leagues',
            codename__in=('add_division', 'change_division', 'view_division',
                          'add_entry', 'change_entry', 'delete_entry', 'view_entry',
                          'add_session', 'change_session', 'delete_session', 'view_session'),
        ))
        division, created = Division.objects.get_or_create(
            name='Demo · Monday Night League',
            level=Division.Level.INTERMEDIATE,
            format=Division.Format.MEN,
            defaults={'advance_count': 4},
        )
        if created:
            for first, second in (
                ('Alex', 'Miles'), ('Cameron', 'Sam'), ('Logan', 'Drew'), ('Jordan', 'Casey'),
            ):
                Entry.objects.create(division=division, name=first, partner=second)
            today = timezone.localdate()
            # The first session is ready for a score-entry demo today.
            start = timezone.make_aware(datetime.combine(today, time(0, 0)))
            for week in range(4):
                slot = start if week == 0 else timezone.make_aware(
                    datetime.combine(today + timedelta(weeks=week), time(18, 0))
                )
                Session.objects.create(
                    division=division, starts=slot, ends=slot + timedelta(hours=2),
                    games=4, courts=2,
                )
            finals = timezone.make_aware(datetime.combine(today + timedelta(weeks=4), time(18)))
            Session.objects.create(division=division, starts=finals,
                                   ends=finals + timedelta(hours=2), games=1, finals=True)
            Game.objects.bulk_create(regular_schedule(division))
        self.stdout.write(f'Player code: {division.join_code}')
        self.stdout.write(f'Spectator code: {division.spectator_code}')
        for entry in division.entries.all():
            self.stdout.write(f'{entry}: {entry.claim_code}')
