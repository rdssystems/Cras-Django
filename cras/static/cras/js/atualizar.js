/* Atualiza sozinha partes da página (filas, indicadores, controle do dia).
   Marcação: <div data-atualizar="URL" data-versao="…" data-unidade="…" data-intervalo="segundos">.
   O servidor (cras/atualizacao.py) responde {versao} se nada mudou, ou {versao, html} se mudou. */
(function () {
    'use strict';

    var alvos = document.querySelectorAll('[data-atualizar]');
    if (!alvos.length || !window.fetch || !window.URL) return;
    var aviso = document.querySelector('[data-atualizado]');

    function dizer(texto, erro) {
        if (!aviso) return;
        aviso.hidden = false;
        aviso.textContent = texto;
        aviso.classList.toggle('erro', !!erro);
        if (erro) aviso.setAttribute('role', 'status'); else aviso.removeAttribute('role');
    }

    function horaAgora() {
        return new Date().toLocaleTimeString('pt-BR');
    }

    // Quem está preenchendo o atendimento não pode perder o que digitou: a troca espera o modal fechar.
    function modalAberto() {
        return !!document.querySelector('.modal.mostrar');
    }

    function acompanhar(alvo) {
        var intervalo = (parseInt(alvo.dataset.intervalo, 10) || 10) * 1000;
        var falhas = 0;
        var timer = null;

        function agendar(espera) {
            clearTimeout(timer);
            timer = setTimeout(buscar, espera);
        }

        function aplicar(dados) {
            // Mantém o foco no mesmo botão "Atender" depois de redesenhar a lista.
            var foco = document.activeElement && document.activeElement.getAttribute
                ? document.activeElement.getAttribute('data-modal-abrir') : null;
            alvo.innerHTML = dados.html;
            alvo.dataset.versao = dados.versao;
            if (window.marcarFormularios) window.marcarFormularios(alvo);
            if (foco) {
                var botao = alvo.querySelector('[data-modal-abrir="' + foco + '"]');
                if (botao) botao.focus();
            }
        }

        function buscar() {
            if (document.hidden) return; // aba em segundo plano não consulta; volta no visibilitychange
            if (modalAberto()) return agendar(intervalo);

            var url = new URL(alvo.dataset.atualizar, window.location.href);
            url.searchParams.set('versao', alvo.dataset.versao || '');
            url.searchParams.set('unidade', alvo.dataset.unidade || '');
            fetch(url, {
                credentials: 'same-origin', cache: 'no-store',
                headers: { 'Accept': 'application/json', 'X-Requested-With': 'fetch' }
            }).then(function (resposta) {
                if (resposta.redirected || resposta.status === 401 || resposta.status === 403) {
                    var sessao = new Error('acesso');
                    sessao.acesso = true;
                    throw sessao;
                }
                if (!resposta.ok) throw new Error('http ' + resposta.status);
                return resposta.json();
            }).then(function (dados) {
                if (dados.recarregar) { window.location.reload(); return; }
                if (dados.html !== undefined && !modalAberto()) aplicar(dados);
                falhas = 0;
                dizer('Atualizado às ' + horaAgora());
                agendar(intervalo);
            }).catch(function (erro) {
                if (erro.acesso) {
                    dizer('Acesso encerrado. Recarregue a página e entre de novo.', true);
                    return; // não adianta insistir
                }
                falhas += 1;
                dizer('Sem conexão com o servidor. Tentando de novo…', true);
                agendar(Math.min(intervalo * Math.pow(2, falhas), 60000));
            });
        }

        document.addEventListener('visibilitychange', function () {
            if (!document.hidden) agendar(300); // voltou para a aba: atualiza já
        });
        agendar(intervalo);
    }

    Array.prototype.forEach.call(alvos, acompanhar);
})();
