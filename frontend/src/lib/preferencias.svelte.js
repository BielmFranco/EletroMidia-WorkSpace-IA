// Preferências visuais de quem usa o app: tema, brilho, opacidade e tamanho
// da fonte. Moram no localStorage desta máquina — é conveniência de quem
// está na frente da tela, não dado do sistema, e por isso não vão para o
// banco. Se o armazenamento falhar (modo privado, permissão), o app abre com
// o padrão e segue funcionando.
//
// A aplicação é só trocar tokens no <html> (ver base.css): nenhum
// componente sabe que estas preferências existem.

const CHAVE = "aidm.preferencias";

export const FONTES = [
  { valor: "pequena", rotulo: "Pequena", zoom: 0.9 },
  { valor: "padrao", rotulo: "Padrão", zoom: 1 },
  { valor: "grande", rotulo: "Grande", zoom: 1.12 },
  { valor: "muito-grande", rotulo: "Muito grande", zoom: 1.25 },
];

// Limites dos controles deslizantes. O brilho não desce abaixo de 80% e a
// opacidade abaixo de 60%: mais que isso e o texto deixa de ser lido.
export const BRILHO = { min: 80, max: 115, passo: 5 };
export const OPACIDADE = { min: 60, max: 100, passo: 5 };

export const PADRAO = Object.freeze({
  tema: "escuro",
  brilho: 100,
  opacidade: 90,
  fonte: "padrao",
});

const limitar = (v, { min, max }) => Math.min(max, Math.max(min, Number(v) || 0));

/** Confere o que veio do armazenamento: valor fora do esperado volta ao padrão. */
export function normalizar(bruto) {
  const p = { ...PADRAO, ...(bruto && typeof bruto === "object" ? bruto : {}) };
  return {
    tema: p.tema === "claro" ? "claro" : "escuro",
    brilho: limitar(p.brilho, BRILHO),
    opacidade: limitar(p.opacidade, OPACIDADE),
    fonte: FONTES.some((f) => f.valor === p.fonte) ? p.fonte : PADRAO.fonte,
  };
}

function ler() {
  try {
    return normalizar(JSON.parse(localStorage.getItem(CHAVE) ?? "null"));
  } catch {
    return { ...PADRAO };
  }
}

export const preferencias = $state(ler());

/** Traduz as preferências nos tokens que o CSS lê. */
export function aplicar(p, raiz = document.documentElement) {
  raiz.dataset.tema = p.tema;
  raiz.style.setProperty("--zoom", String(FONTES.find((f) => f.valor === p.fonte).zoom));
  raiz.style.setProperty("--alfa-painel", String(p.opacidade / 100));
  // Brilho 100% não aplica filtro nenhum: filtro no <html> tem custo de
  // desenho, e quem não mexeu no controle não deve pagá-lo.
  raiz.style.setProperty("--filtro", p.brilho === 100 ? "none" : `brightness(${p.brilho / 100})`);
}

function salvar(p) {
  try {
    localStorage.setItem(CHAVE, JSON.stringify(p));
  } catch {
    /* sem armazenamento, a preferência vale só até fechar o app */
  }
}

export function restaurarPadrao() {
  Object.assign(preferencias, PADRAO);
}

// Primeira aplicação já, na carga do módulo: o $effect abaixo só roda no
// próximo ciclo, e o app apareceria um instante no tema errado.
aplicar(preferencias);

// Aplica e salva a cada mudança, durante toda a vida do app.
$effect.root(() => {
  $effect(() => {
    const atual = { ...preferencias };
    aplicar(atual);
    salvar(atual);
  });
});
