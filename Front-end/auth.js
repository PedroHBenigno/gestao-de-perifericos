const API_BASE = `http://${window.location.hostname}:8000`;

let loginEmAndamento = null;

async function solicitarLogin() {
  if (loginEmAndamento) return loginEmAndamento;

  loginEmAndamento = (async () => {
    const credenciais = await abrirModalLogin();
    if (!credenciais) return false;

    const response = await fetch(`${API_BASE}/login`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credenciais),
    });

    if (!response.ok) {
      alert("Usuário ou senha inválidos.");
      return false;
    }

    return true;
  })();

  try {
    return await loginEmAndamento;
  } finally {
    loginEmAndamento = null;
  }
}

function abrirModalLogin() {
  return new Promise((resolve) => {
    const overlay = document.createElement("div");
    overlay.style.cssText =
      "position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.7);display:flex;align-items:center;justify-content:center;padding:20px;backdrop-filter:blur(4px);";

    const form = document.createElement("form");
    form.style.cssText =
      "width:100%;max-width:380px;background:#1c1c21;color:#f1f1f5;border:1px solid #2e2e36;border-radius:14px;padding:28px;font-family:Inter,'Segoe UI',system-ui,sans-serif;box-shadow:0 20px 60px rgba(0,0,0,.5);animation:fadeSlideIn .2s ease";

    const style = document.createElement("style");
    style.textContent = `
      @keyframes fadeSlideIn { from { opacity:0; transform:translateY(12px); } to { opacity:1; transform:translateY(0); } }
      .login-input { box-sizing:border-box; width:100%; margin-top:6px; padding:10px 12px; border-radius:8px; border:1px solid #2e2e36; background:#18181d; color:#f1f1f5; font-size:14px; font-family:inherit; outline:none; transition:border-color .15s ease, box-shadow .15s ease; }
      .login-input:focus { border-color:#d97706; box-shadow:0 0 0 3px rgba(217,119,6,.15); }
      .login-btn { padding:10px 18px; border-radius:8px; border:0; font-size:14px; font-weight:600; font-family:inherit; cursor:pointer; transition:background .15s ease, transform .15s ease; }
      .login-btn:active { transform:scale(.97); }
    `;
    document.head.appendChild(style);

    form.innerHTML = `
      <h2 style="margin:0 0 4px;font-size:20px;font-weight:700;letter-spacing:-.02em;">Acesso restrito</h2>
      <p style="margin:0 0 20px;color:#a1a1aa;font-size:14px;">Informe suas credenciais para continuar.</p>
      <label style="display:block;margin-bottom:14px;font-size:13px;font-weight:500;color:#a1a1aa;">Usuário
        <input name="usuario" autocomplete="username" required class="login-input">
      </label>
      <label style="display:block;margin-bottom:22px;font-size:13px;font-weight:500;color:#a1a1aa;">Senha
        <input name="senha" type="password" autocomplete="current-password" required class="login-input">
      </label>
      <div style="display:flex;gap:10px;justify-content:flex-end;">
        <button type="button" data-cancelar class="login-btn" style="background:transparent;color:#a1a1aa;border:1px solid #2e2e36;">Cancelar</button>
        <button type="submit" class="login-btn" style="background:#d97706;color:white;">Entrar</button>
      </div>
    `;

    overlay.appendChild(form);
    document.body.appendChild(overlay);
    form.elements.usuario.focus();

    function fechar(valor) {
      overlay.remove();
      style.remove();
      resolve(valor);
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      fechar({
        usuario: form.elements.usuario.value,
        senha: form.elements.senha.value,
      });
    });

    form.querySelector("[data-cancelar]").addEventListener("click", () => fechar(null));
  });
}

async function authFetch(url, options = {}) {
  const response = await fetch(url, { ...options, credentials: "include" });
  if (response.status !== 401) return response;

  const autenticado = await solicitarLogin();
  if (!autenticado) return response;

  return fetch(url, { ...options, credentials: "include" });
}
