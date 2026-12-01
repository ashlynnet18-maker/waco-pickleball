import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


def random_code():
    return ''.join(secrets.choice('23456789ACDEFHJKMNPQRTUVWXY') for _ in range(9))



def access_code():
    return 'P' + random_code()[1:]


def spectator_code():
    return 'S' + random_code()[1:]


class Division(models.Model):
    class Level(models.TextChoices):
        BEGINNER = 'beginner', 'Beginner'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        ADVANCED = 'advanced', 'Advanced'

    class Format(models.TextChoices):
        WOMEN = 'women', "Women's doubles"
        MEN = 'men', "Men's doubles"
        MIXED = 'mixed', 'Mixed doubles'
        SCRAMBLE = 'scramble', 'Scramble'

    name = models.CharField(max_length=100)
    level = models.CharField(max_length=12, choices=Level)
    format = models.CharField(max_length=8, choices=Format)
    location = models.CharField(max_length=120, blank=True)
    roster_size = models.PositiveSmallIntegerField(
        default=4, validators=[MinValueValidator(2), MaxValueValidator(32)]
    )
    join_code = models.CharField(max_length=9, unique=True, default=access_code, editable=False)
    spectator_code = models.CharField(max_length=9, unique=True, default=spectator_code, editable=False)
    advance_count = models.PositiveSmallIntegerField(
        default=0, choices=[(0, 'No finals'), *((n, str(n)) for n in (2, 4, 6, 8))]
    )
    rank_by_points = models.BooleanField(default=False, verbose_name='Rank by total points first')
    points_to_win = models.PositiveSmallIntegerField(default=11, validators=[MinValueValidator(1)])
    win_by_two = models.BooleanField(default=False)

    @property
    def scramble(self):
        return self.format == self.Format.SCRAMBLE

    def __str__(self):
        return f'{self.name} · {self.get_level_display()} · {self.get_format_display()}'


class Entry(models.Model):
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='entries')
    name = models.CharField(max_length=100)
    partner = models.CharField(max_length=100, blank=True)
    claim_code = models.CharField(max_length=9, unique=True, default=random_code, editable=False)

    class Meta:
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(fields=['division', 'name', 'partner'], name='unique_roster_entry')
        ]

    def __str__(self):
        return f'{self.name} & {self.partner}' if self.partner else self.name


class Session(models.Model):
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name='sessions')
    starts = models.DateTimeField()
    ends = models.DateTimeField()
    game_minutes = models.PositiveSmallIntegerField(default=15, validators=[MinValueValidator(1)])
    games = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(200)])
    first_court = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(8)]
    )
    courts = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1), MaxValueValidator(8)]
    )
    finals = models.BooleanField(default=False, help_text='Reserve this session for playoffs.')

    class Meta:
        ordering = ['starts', 'pk']

    def clean(self):
        from django.core.exceptions import ValidationError
        from django.utils.timezone import localtime
        if self.starts and self.ends:
            if self.ends <= self.starts:
                raise ValidationError('End time must be after start time.')
            if localtime(self.starts).date() != localtime(self.ends).date():
                raise ValidationError('Use one calendar date per session.')
        if self.first_court and self.courts and self.first_court + self.courts > 9:
            raise ValidationError('Court numbers must stay within courts 1–8.')

    def __str__(self):
        from django.utils.timezone import localtime
        return localtime(self.starts).strftime('%a, %b %d · %I:%M %p')


class Game(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='matches')
    starts = models.DateTimeField()
    court = models.PositiveSmallIntegerField()
    round_number = models.PositiveSmallIntegerField()
    stage = models.PositiveSmallIntegerField(default=0)
    a = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name='+')
    b = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name='+')
    a_partner = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name='+', null=True)
    b_partner = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name='+', null=True)
    score_a = models.PositiveSmallIntegerField(null=True)
    score_b = models.PositiveSmallIntegerField(null=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ['starts', 'court', 'pk']
        constraints = [
            models.UniqueConstraint(fields=['session', 'starts', 'court'], name='unique_session_court_slot')
        ]

    @property
    def side_a(self):
        return f'{self.a} & {self.a_partner}' if self.a_partner else str(self.a)

    @property
    def side_b(self):
        return f'{self.b} & {self.b_partner}' if self.b_partner else str(self.b)

    @property
    def participants(self):
        return {self.a_id, self.b_id, self.a_partner_id, self.b_partner_id} - {None}
