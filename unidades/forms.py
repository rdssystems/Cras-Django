from django import forms

from .models import Unidade


class UnidadeForm(forms.ModelForm):
    class Meta:
        model = Unidade
        fields = ['nome', 'cidade', 'ativa']
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CRAS …'}),
            'cidade': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def clean_nome(self):
        nome = ' '.join(self.cleaned_data['nome'].split())
        if Unidade.objects.exclude(pk=self.instance.pk).filter(nome__iexact=nome).exists():
            raise forms.ValidationError('Já existe uma unidade com esse nome.')
        return nome
