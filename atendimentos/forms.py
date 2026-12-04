from django import forms

from .models import MotivoDoAtendimento


class MotivoForm(forms.Form):
    nome = forms.CharField(
        label='Novo motivo', max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: ORIENTAÇÃO BPC'}),
    )

    def __init__(self, *args, unidade=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.unidade = unidade

    def clean_nome(self):
        # Maiúsculas e espaços simples, como os motivos que já existem.
        nome = ' '.join(self.cleaned_data['nome'].split()).upper()
        if MotivoDoAtendimento.objects.da_unidade(self.unidade).filter(nome__iexact=nome).exists():
            raise forms.ValidationError('Esse motivo já está na lista.')
        return nome
