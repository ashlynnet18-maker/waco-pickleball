from django import forms


class CodeForm(forms.Form):
    code = forms.CharField(max_length=16, label='Access code')


class ClaimForm(forms.Form):
    code = forms.CharField(max_length=16, label='Roster PIN')


class ScoreForm(forms.Form):
    score_a = forms.IntegerField(min_value=0, max_value=999)
    score_b = forms.IntegerField(min_value=0, max_value=999)

    def __init__(self, *args, game, **kwargs):
        super().__init__(*args, **kwargs)
        self.division = game.session.division
        self.fields['score_a'].label = game.side_a
        self.fields['score_b'].label = game.side_b

    def clean(self):
        data = super().clean()
        if 'score_a' not in data or 'score_b' not in data:
            return data
        high, low = sorted((data['score_a'], data['score_b']), reverse=True)
        target = self.division.points_to_win
        margin = 2 if self.division.win_by_two else 1
        if high != max(target, low + margin):
            raise forms.ValidationError(
                f'Enter a finished game to {target}, with a winning margin of at least {margin}.'
            )
        return data
