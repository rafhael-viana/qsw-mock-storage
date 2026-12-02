// Funções compartilhadas pelas páginas da interface.

// ---------- Sessão (token salvo no navegador após o login) ----------

function obterToken() {
  return localStorage.getItem("token");
}

function salvarSessao(token, usuario) {
  localStorage.setItem("token", token);
  localStorage.setItem("usuario", usuario);
}

function limparSessao() {
  localStorage.removeItem("token");
  localStorage.removeItem("usuario");
}

let redirecionandoParaLogin = false;

function irParaLogin(mensagem) {
  if (redirecionandoParaLogin) return; // mantém só o primeiro redirecionamento
  redirecionandoParaLogin = true;
  const params = new URLSearchParams({ next: window.location.pathname + window.location.search });
  if (mensagem) params.set("msg", mensagem);
  window.location.replace(`/ui/login.html?${params}`);
}

// Chamada no topo das páginas protegidas: sem token, manda para o login.
function exigirLogin() {
  if (!obterToken()) {
    irParaLogin("Faça login para continuar.");
    return false;
  }
  return true;
}

async function sair() {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch (e) {
    // Mesmo se o token já tiver expirado, a sessão local é encerrada.
  }
  limparSessao();
  window.location.href = "/ui/login.html";
}

// ---------- Chamadas à API ----------

async function api(caminho, opcoes = {}) {
  const headers = { "Content-Type": "application/json" };
  const token = obterToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const resposta = await fetch(caminho, { headers, ...opcoes });

  // Token ausente/inválido numa rota protegida: volta para o login.
  if (resposta.status === 401 && caminho !== "/auth/login") {
    limparSessao();
    irParaLogin("Sua sessão expirou. Entre novamente.");
    throw new Error("Não autenticado");
  }

  if (resposta.status === 204) return null;

  const corpo = await resposta.json().catch(() => null);
  if (!resposta.ok) {
    throw new Error(traduzirErro(corpo, resposta.status));
  }
  return corpo;
}

// Converte o "detail" do FastAPI (texto ou lista de erros de validação) em mensagem legível.
function traduzirErro(corpo, status) {
  if (!corpo || !corpo.detail) return `Erro ${status}`;
  if (typeof corpo.detail === "string") return corpo.detail;
  return corpo.detail
    .map((e) => `${e.loc[e.loc.length - 1]}: ${e.msg}`)
    .join("; ");
}

function mostrarMensagem(texto, tipo = "sucesso") {
  const caixa = document.querySelector("[data-testid='mensagem']");
  caixa.textContent = texto;
  caixa.className = `mensagem ${tipo}`;
  caixa.hidden = false;
}

// Mensagem enviada por outra página via ?msg=... (ex.: após cadastrar um produto).
function mostrarMensagemDaUrl(tipo = "sucesso") {
  const params = new URLSearchParams(window.location.search);
  const msg = params.get("msg");
  if (msg) mostrarMensagem(msg, tipo);
}

function formatarPreco(valor) {
  return Number(valor).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function marcarLinkAtivo() {
  const atual = window.location.pathname.replace(/index\.html$/, "");
  document.querySelectorAll(".sidebar nav a").forEach((link) => {
    const destino = new URL(link.href).pathname.replace(/index\.html$/, "");
    if (destino === atual) link.classList.add("ativo");
  });
}

// Mostra o usuário logado e liga o botão "Sair" da barra lateral.
function prepararBarraLateral() {
  const nome = document.querySelector("[data-testid='usuario-logado']");
  if (nome) nome.textContent = localStorage.getItem("usuario") || "";
  const botao = document.querySelector("[data-testid='botao-sair']");
  if (botao) botao.addEventListener("click", sair);
}

document.addEventListener("DOMContentLoaded", () => {
  marcarLinkAtivo();
  prepararBarraLateral();
});
