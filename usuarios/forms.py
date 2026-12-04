from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db.models import Q

from unidades.models import Unidade

from .limite import bloqueado_ate, minutos_restantes

from .models import Usuario

CAMPOS = ['first_name', 'last_name', 'username', 'email', 'unidade', 'cargo', 'is_superuser']
ROTULOS = {
    'first_name': 'Nome',
    'last_name': 'Sobrenome',
    'username': 'Usuário (para entrar no sistema)',
    'email': 'E-mail',
    'unidade': 'Unidade',
    'cargo': 'Cargo',
    'is_superuser': 'Administrador do sistema (acessa todas as unidades e gerencia contas e unidades)',
    'is_active': 'Conta ativa',
}


def estilizar(form):
    for nome, campo in form.fields.items():
        if isinstance(campo.widget, forms.CheckboxInput):
            continue
        classe = 'form-select' if isinstance(campo.widget, forms.Select) else 'form-control'
        campo.widget.attrs.setdefault('class', classe)
    form.fields['first_name'].required = True
    form.fields['cargo'].choices = [('', 'Selecione…'), *Usuario.Cargo.choices]
    # Só unidades ativas, mais a que a conta já tem.
    form.fields['unidade'].queryset = Unidade.objects.filter(Q(ativa=True) | Q(pk=form.instance.unidade_id))
    form.fields['unidade'].empty_label = 'Selecione…'


def validar_vinculo(form, dados):
    # Quem não é administrador precisa de unidade (o que ele enxerga) e de cargo (as filas que atende).
    if dados.get('is_superuser'):
        return
    if not dados.get('unidade'):
        form.add_error('unidade', 'Escolha a unidade.')
    if not dados.get('cargo'):
        form.add_error('cargo', 'Escolha o cargo.')


class UsuarioCriarForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = CAMPOS
        labels = ROTULOS
        help_texts = {'username': ''}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilizar(self)

    def clean(self):
        dados = super().clean()
        validar_vinculo(self, dados)
        return dados

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.is_staff = usuario.is_superuser  # administrador também entra no /admin/
        if commit:
            usuario.save()
        return usuario


class UsuarioEditarForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = [*CAMPOS, 'is_active']
        labels = ROTULOS
        help_texts = {'username': '', 'is_superuser': '', 'is_active': ''}

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor
        estilizar(self)

    def clean(self):
        dados = super().clean()
        validar_vinculo(self, dados)
        if self.editor and self.instance.pk == self.editor.pk:
            # Evita trancar o sistema sem nenhum administrador.
            if not dados.get('is_superuser'):
                self.add_error('is_superuser', 'Você não pode tirar o seu próprio acesso de administrador.')
            if not dados.get('is_active'):
                self.add_error('is_active', 'Você não pode desativar a sua própria conta.')
        return dados

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.is_staff = usuario.is_superuser
        if commit:
            usuario.save()
        return usuario


class LoginComLimite(AuthenticationForm):
    """Tela de login: depois de 5 senhas erradas em 15 minutos, avisa quanto falta para tentar de novo."""

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'Usuário ou senha inválidos.',
        'bloqueado': 'Muitas tentativas. Aguarde %(minutos)d minuto(s) para tentar de novo.',
    }

    def clean(self):
        usuario = self.cleaned_data.get('username')
        ate = bloqueado_ate(usuario) if usuario else None
        if ate:
            raise forms.ValidationError(
                self.error_messages['bloqueado'], code='bloqueado', params={'minutos': minutos_restantes(ate)},
            )
        return super().clean()
