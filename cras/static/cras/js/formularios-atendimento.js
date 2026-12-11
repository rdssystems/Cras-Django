(function () {
    'use strict';
    var modal = document.getElementById('modal-formulario');
    var quadros = document.getElementById('formularios-quadros');
    var form = document.querySelector('form[action$="/concluir/"]');
    var chaveSessao = 'cras-consultas-' + form.dataset.usuario + '-' + form.dataset.atendimento;
    var sujo = false;
    var ativo;
    var consultas = [];
    try { consultas = JSON.parse(sessionStorage.getItem(chaveSessao) || '[]'); } catch (erro) { consultas = []; }
    if (!Array.isArray(consultas)) consultas = [];
    function marcarPreenchido(chave) {
        var item = document.querySelector('[data-item-formulario="' + chave + '"]');
        if (!item) return;
        item.querySelector('input').disabled = false;
        item.querySelector('.formulario-estado').textContent = 'Preenchido';
        item.classList.add('formulario-concluido');
    }
    consultas.filter(function (chave) { return chave === 'cad_atualizacao' || chave === 'cad_novo'; })
        .forEach(marcarPreenchido);
    document.querySelectorAll('[data-formulario]').forEach(function (botao) {
        botao.addEventListener('click', function () {
            var chave = botao.dataset.formulario;
            var quadro = quadros.querySelector('[data-chave="' + chave + '"]');
            quadros.querySelectorAll('iframe').forEach(function (item) { item.hidden = true; });
            if (!quadro) {
                quadro = document.createElement('iframe');
                quadro.dataset.chave = chave;
                quadro.title = 'Formulário ' + botao.dataset.rotulo;
                quadro.src = botao.dataset.url;
                quadros.appendChild(quadro);
            }
            quadro.hidden = false;
            ativo = quadro;
            document.getElementById('modal-formulario-titulo').textContent = botao.dataset.rotulo;
            modal.showModal();
        });
    });
    document.getElementById('fechar-formulario').addEventListener('click', function () { modal.close(); });
    window.addEventListener('message', function (evento) {
        if (evento.origin !== window.location.origin || !ativo || evento.source !== ativo.contentWindow || !evento.data) return;
        if (evento.data.tipo === 'ficha-salva') {
            marcarPreenchido(ativo.dataset.chave);
            ativo.remove();
            ativo = null;
            modal.close();
        }
        if (evento.data.tipo === 'consulta-alterada') sujo = true;
        if (evento.data.tipo === 'consulta-concluida' && (ativo.dataset.chave === 'cad_atualizacao' || ativo.dataset.chave === 'cad_novo')) {
            var chave = ativo.dataset.chave;
            marcarPreenchido(chave);
            if (consultas.indexOf(chave) === -1) consultas.push(chave);
            try { sessionStorage.setItem(chaveSessao, JSON.stringify(consultas)); } catch (erro) { /* armazenamento indisponível */ }
            modal.close();
        }
    });
    var confirmado = false;
    form.addEventListener('submit', function (evento) {
        if (sujo && !confirmado && !(evento.submitter && evento.submitter.hasAttribute('formaction'))) {
            evento.preventDefault();
            var botao = evento.submitter;
            window.confirmarAcao({
                titulo: 'Concluir atendimento',
                texto: 'Os dados da consulta CadÚnico não são gravados. Você já imprimiu ou salvou em PDF?',
                botao: 'Sim, concluir',
            }, function () { confirmado = true; form.requestSubmit(botao); });
            return;
        }
        try { sessionStorage.removeItem(chaveSessao); } catch (erro) { /* armazenamento indisponível */ }
    });
}());
