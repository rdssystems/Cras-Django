(function () {
    'use strict';
    var secao = document.getElementById('consulta-cadunico');
    if (!secao) return;
    var nomes = ['ATUALIZAÇÃO CADASTRAL - CADÚNICO', 'CADASTRO NOVO - CADÚNICO'];
    var motivos = Array.from(document.querySelectorAll('input[name="motivo"]')).filter(function (item) {
        return nomes.indexOf(item.value) !== -1;
    });
    function atualizar() {
        secao.hidden = !motivos.some(function (item) { return item.checked; });
    }
    motivos.forEach(function (item) { item.addEventListener('change', atualizar); });
    document.querySelectorAll('[data-abrir-consulta]').forEach(function (botao) {
        botao.addEventListener('click', function () {
            var motivo = motivos.find(function (item) { return item.value === botao.dataset.abrirConsulta; });
            if (motivo) motivo.checked = true;
            atualizar();
            secao.scrollIntoView({behavior: 'smooth', block: 'start'});
            document.getElementById('consulta-titulo').focus();
        });
    });
    atualizar();
    secao.closest('form').addEventListener('submit', function (evento) {
        if (!secao.hidden && !(evento.submitter && evento.submitter.hasAttribute('formaction')) &&
            !window.confirm('Os dados do formulário de consulta não serão gravados. Você já imprimiu ou salvou em PDF?')) {
            evento.preventDefault();
        }
    });
    document.getElementById('consulta-imprimir').addEventListener('click', function () {
        var original = document.getElementById('consulta-conteudo');
        var copia = original.cloneNode(true);
        copia.id = 'consulta-impressao';
        var campos = original.querySelectorAll('input, select, textarea');
        copia.querySelectorAll('input, select, textarea').forEach(function (campo, indice) {
            var origem = campos[indice];
            var valor = origem.value.trim();
            var texto = document.createElement('span');
            texto.className = 'consulta-valor';
            if (origem.type === 'checkbox') {
                texto.textContent = origem.checked ? '☒ ' : '☐ ';
                texto.className = 'consulta-marca';
            } else {
                if (origem.type === 'date' && valor) {
                    var partes = valor.split('-');
                    valor = partes[2] + '/' + partes[1] + '/' + partes[0];
                }
                texto.textContent = valor || '________________________________';
            }
            campo.replaceWith(texto);
        });
        document.body.appendChild(copia);
        try { window.print(); } finally { copia.remove(); }
    });
}());
