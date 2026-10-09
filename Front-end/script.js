// Variável global para guardar a LISTA de colaboradores puxados do e-mail
let listaColaboradoresEmail = [];

document.addEventListener("DOMContentLoaded", () => {
  const btnBuscarAdmissao = document.getElementById("btn-buscar-admissao");
  const btnEnviarTudo = document.getElementById("btnEnviarTudo");
  const btnCriarCards = document.getElementById("btnCriarCards"); // Garantir a captura do botão
  const tbodyAdmissao = document.getElementById("tbody-admissao");
  const statusMsg = document.getElementById("status-msg");

  // Função para mostrar mensagens na tela
  function mostrarMensagem(texto, tipo) {
    statusMsg.textContent = texto;
    statusMsg.className = "status-banner";

    if (tipo === "sucesso" || tipo === "#5cb85c") {
      statusMsg.style.background = "rgba(27, 122, 61, 0.2)";
      statusMsg.style.color = "#5cb85c";
      statusMsg.style.border = "1px solid rgba(27, 122, 61, 0.3)";
    } else if (tipo === "erro" || tipo === "#d9534f") {
      statusMsg.style.background = "rgba(217, 83, 79, 0.15)";
      statusMsg.style.color = "#d9534f";
      statusMsg.style.border = "1px solid rgba(217, 83, 79, 0.3)";
    } else {
      statusMsg.style.background = "rgba(240, 173, 78, 0.15)";
      statusMsg.style.color = "#f0ad4e";
      statusMsg.style.border = "1px solid rgba(240, 173, 78, 0.3)";
    }
  }

  if (btnBuscarAdmissao) {
    btnBuscarAdmissao.addEventListener('click', async () => {
      mostrarMensagem("⏳ Conectando ao Gmail e buscando admissões...", "#f0ad4e");
      btnBuscarAdmissao.disabled = true;
      if (btnEnviarTudo) btnEnviarTudo.disabled = true;
      if (btnCriarCards) btnCriarCards.disabled = true;
      if (tbodyAdmissao) tbodyAdmissao.innerHTML = "";

      try {
        const response = await authFetch('http://127.0.0.1:8000/buscar_admissao');
        const json = await response.json();

        if (response.ok && json.status === "sucesso") {
          listaColaboradoresEmail = json.dados;
          if (listaColaboradoresEmail.length === 0) {
            if (tbodyAdmissao) tbodyAdmissao.innerHTML = `<tr><td colspan="6" class="msg-empty">Nenhum dado válido na tabela do e-mail.</td></tr>`;
            return;
          }

          if(tbodyAdmissao) tbodyAdmissao.innerHTML = "";
          listaColaboradoresEmail.forEach(colab => {
            let kitHtml = "";
            if (colab.itens_perifericos) {
              const itensArray = colab.itens_perifericos.split(', ');
              kitHtml = `<ul class="kit-list">` +
                itensArray.map(item => `<li>${item.trim()}</li>`).join('') + `</ul>`;
            } else {
              kitHtml = `<span class="kit-missing">❌ Kit não localizado</span>`;
            }

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td class="cell-bold">${colab.funcionario || colab.nome}</td>
                <td class="cell-center">${colab.matricula}</td>
                <td class="cell-highlight">${colab.cargo}</td>
                <td class="cell-mono">${colab.cc || colab.centro_custo || colab.c_custo}</td>
                <td class="cell-mono">${colab.projeto}</td>
                <td class="cell-mono">${colab.perfil_notebook || ""}</td>
                <td class="cell-mono">${colab.modelos_sugeridos || ""}</td>
                <td class="cell-kit">${kitHtml}</td>
            `;
            if(tbodyAdmissao) tbodyAdmissao.appendChild(tr);
          });

          mostrarMensagem(`✅ Sucesso! ${listaColaboradoresEmail.length} admissão(ões) carregada(s).`, "sucesso");
          if (btnEnviarTudo) btnEnviarTudo.disabled = false;
          if (btnCriarCards) btnCriarCards.disabled = false;
        } else {
          mostrarMensagem(`⚠️ Erro: ${json.detail || "Não encontrado"}`, "erro");
        }
      } catch (erro) {
        console.error(erro);
        mostrarMensagem("❌ Erro ao conectar com o Python.", "erro");
      } finally {
        btnBuscarAdmissao.disabled = false;
        btnBuscarAdmissao.classList.remove("btn-loading");
      }
    });
  }

  async function salvarNoBanco() {
    try {
      const payloadCards = {
        solicitacoes: listaColaboradoresEmail.map(colab => ({
          nome: colab.funcionario || colab.nome || "",
          matricula: String(colab.matricula),
          cargo: colab.cargo || "",
          c_custo: String(colab.cc || colab.centro_custo || colab.c_custo || ""),
          projeto: colab.projeto || "",
          kit_perifericos: colab.itens_perifericos || "Kit não localizado"
        }))
      };

      const responseBanco = await authFetch('http://127.0.0.1:8000/criar_solicitacoes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payloadCards)
      });

      return responseBanco.ok;
    } catch (error) {
      console.error("Falha na requisição para salvar no banco:", error);
      return false;
    }
  }

  function finalizarAcao() {
    if (tbodyAdmissao) {
      tbodyAdmissao.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #777; padding: 20px;">Aguardando nova busca...</td></tr>`;
    }
  }

  // ==========================================
  // 2. ENVIAR PARA O PYTHON (ENVIAR TUDO)
  // ==========================================
  if (btnEnviarTudo) {
    btnEnviarTudo.addEventListener("click", async () => {
      if (listaColaboradoresEmail.length === 0) return;

      mostrarMensagem(`⏳ Processando ${listaColaboradoresEmail.length} solicitação(ões)...`, "carregando");
      btnEnviarTudo.disabled = true;
      btnEnviarTudo.classList.add("btn-loading");

      let erros = 0;
      let sucessos = 0;

      // Envia cada colaborador individualmente
      for (const colab of listaColaboradoresEmail) {
        const itensParaEnviar = colab.itens_perifericos || "Kit não localizado (Cargo: " + colab.cargo + ")";

        const payload = {
          matricula: String(colab.matricula || ""),
          colaborador: colab.funcionario,
          cargo: colab.cargo,
          lista_perifericos: itensParaEnviar,
          perfil_notebook: colab.perfil_notebook || "",
          modelos_sugeridos: colab.modelos_sugeridos || "",
        };

        try {
            // Substitua esta URL caso a sua rota de enviar e-mail seja diferente
            const res = await authFetch('http://127.0.0.1:8000/solicitar', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (res.ok) sucessos++; else erros++;
        } catch(e) {
            erros++;
        }
      }

      mostrarMensagem(`✅ Finalizado: ${sucessos} sucesso(s), ${erros} erro(s).`, erros === 0 ? "sucesso" : "erro");
      btnEnviarTudo.disabled = false;
      btnEnviarTudo.classList.remove("btn-loading");
    });
  }

  // ==================================================
  // BOTÃO CRIAR CARDS (Index)
  // ==================================================
  if (btnCriarCards) {
    btnCriarCards.addEventListener('click', async () => {
      if (listaColaboradoresEmail.length === 0) return;
      mostrarMensagem(`⏳ Criando cards no banco de dados...`, "carregando");
      btnCriarCards.disabled = true;
      if (btnEnviarTudo) btnEnviarTudo.disabled = true;

      const bancoSucesso = await salvarNoBanco();
      if (bancoSucesso) {
        mostrarMensagem("✅ Cards criados com sucesso!", "sucesso");
        finalizarAcao();
      } else {
        mostrarMensagem("Erro ao criar cards no banco de dados.", "erro");
        btnCriarCards.disabled = false;
        if (btnEnviarTudo) btnEnviarTudo.disabled = false;
      }
    });
  }

  // ==================================================
  // 🎴 SISTEMA KANBAN: DISTRIBUIÇÃO E MOVIMENTAÇÃO
  // ==================================================
  let idCardParaDeletar = null;

  async function carregarCardsDoBanco() {
    const colunas = {
      "Triagem": document.getElementById('coluna-triagem'),
      "Documento Criado": document.getElementById('coluna-documento-criado'),
      "Espera": document.getElementById('coluna-espera'),
      "Concluido": document.getElementById('coluna-concluido'),
      "Arquivado": document.getElementById('coluna-arquivado')
    };

    // Se nenhuma coluna existir na página atual (ex: index.html), cancela a execução silenciosamente
    if (!colunas["Triagem"] && !colunas["Documento Criado"]) return;

    try {
      const response = await authFetch('http://127.0.0.1:8000/listar_solicitacoes');
      if (response.ok) {
        const solicitacoes = await response.json();

        Object.values(colunas).forEach(col => { if (col) col.innerHTML = ''; });

        solicitacoes.forEach(card => {
          const statusCard = card.status || "Triagem";
          const containerDestino = colunas[statusCard] || colunas["Triagem"];

          if (!containerDestino) return;

          const cardHtml = `
            <div class="card-kanban" 
                 id="card-${card.id}" 
                 draggable="true" 
                 style="background: #2a2a2a; border-left: 4px solid #d97706; padding: 15px; border-radius: 6px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); color: #fff; cursor: grab; user-select: none; position: relative;">
                
                <div style="display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 1px solid #444; padding-bottom: 5px; margin-bottom: 8px; gap: 10px;">
                    <h4 style="margin: 0; font-size: 1.1rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1;">${card.nome}</h4>
                    <button onclick="deletarCard(${card.id})" 
                            title="Remover card"
                            style="background: none; border: none; color: #ef4444; cursor: pointer; font-size: 1.2rem; padding: 0px; line-height: 1; transition: transform 0.1s; width: auto; margin: 0;">
                        &times;
                    </button>
                </div>

                <p style="margin: 4px 0; font-size: 0.85rem;"><strong>Matrícula:</strong> <span style="color: #bbb;">${card.matricula}</span></p>
                <p style="margin: 4px 0; font-size: 0.85rem;"><strong>Cargo:</strong> <span style="color: #bbb;">${card.cargo}</span></p>
                <p style="margin: 4px 0; font-size: 0.85rem;"><strong>Projeto:</strong> <span style="color: #bbb;">${card.projeto}</span></p>
            </div>
          `;

          containerDestino.insertAdjacentHTML('beforeend', cardHtml);

          const elementoCard = document.getElementById(`card-${card.id}`);
          if (elementoCard) {
            elementoCard.addEventListener('dragstart', (e) => {
              e.dataTransfer.setData('text/plain', card.id);
              elementoCard.style.opacity = '0.4';
            });

            elementoCard.addEventListener('dragend', () => {
              elementoCard.style.opacity = '1';
            });
          }
        });
      }
    } catch (error) {
      console.error("Erro ao carregar cards do banco:", error);
    }
  }

  const modalDelete = document.getElementById('deleteModal');
  const btnCancelarExclusao = document.getElementById('btnCancelarExclusao');

  if (btnCancelarExclusao) {
    btnCancelarExclusao.addEventListener('click', () => {
      if (modalDelete) modalDelete.style.display = 'none';
      idCardParaDeletar = null;
    });
  }

  // Inicializa o evento de Dropzone para cada coluna do Kanban
  function inicializarColunasDropzone() {
      const areasSolta = document.querySelectorAll('[id^="coluna-"]');
      areasSolta.forEach(coluna => {
          coluna.addEventListener('dragover', (e) => {
              e.preventDefault();
              coluna.classList.add('drag-over');
          });

          coluna.addEventListener('dragleave', () => {
              coluna.classList.remove('drag-over');
          });

          coluna.addEventListener('drop', async (e) => {
              e.preventDefault();
              coluna.classList.remove('drag-over');
              
              const idCard = e.dataTransfer.getData('text/plain');
              const elementoCard = document.getElementById(`card-${idCard}`);
              
              if (elementoCard && coluna) {
                  coluna.appendChild(elementoCard); 
                  const novoStatus = coluna.id.replace('coluna-', '').replace('-', ' ').replace(/\b\w/g, l => l.toUpperCase()); // Formata de volta
                  
                  // Mapeamento específico se necessário
                  let statusFormatado = novoStatus;
                  if (coluna.id === "coluna-triagem") statusFormatado = "Triagem";
                  if (coluna.id === "coluna-documento-criado") statusFormatado = "Documento Criado";
                  if (coluna.id === "coluna-concluido") statusFormatado = "Concluido";
                  if (coluna.id === "coluna-arquivado") statusFormatado = "Arquivado";

                  await atualizarStatusNoBanco(idCard, statusFormatado);
              }
          });
      });
  }

  async function atualizarStatusNoBanco(id, novoStatus) {
    try {
      const response = await authFetch('http://127.0.0.1:8000/atualizar_status_solicitacao', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: parseInt(id), novo_status: novoStatus })
      });
      if (!response.ok) {
        console.error("O backend recusou a atualização do card.");
      }
    } catch (error) {
      console.error("Erro de rede ao conectar com a rota de atualização:", error);
    }
  }

  // Função global atrelada ao botão de remoção
  window.deletarCard = function(id) {
      idCardParaDeletar = id;
      if (modalDelete) modalDelete.style.display = 'flex';
      else alert(`Deseja remover o card ${id}? (Implemente o modalDelete)`);
  }

  // Inicializadores executam com segurança em qualquer tela
  carregarCardsDoBanco();
  inicializarColunasDropzone();
});