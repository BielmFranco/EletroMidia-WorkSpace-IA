// Formatação de data e texto. Tudo trabalha em cima da string ISO que a API
// manda, sem passar por `new Date(iso)`: o construtor leria "2026-11-16" como
// meia-noite UTC e, num fuso negativo, a tela mostraria o dia anterior.

export const ROTULO_PRIO = {
  critica: "Crítica",
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
};

export const DIAS_SEMANA = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

export const MES_CURTO = [
  "jan", "fev", "mar", "abr", "mai", "jun",
  "jul", "ago", "set", "out", "nov", "dez",
];

/** "2026-11-16" vira "16/11/2026". */
export function diaMes(iso) {
  return iso ? iso.split("-").reverse().join("/") : "";
}

/** Período do serviço: um dia só mostra uma data; vários mostram o intervalo. */
export function textoPeriodo(inicio, fim) {
  if (!inicio) return "";
  if (!fim || fim === inicio) return diaMes(inicio);
  return `${diaMes(inicio)} a ${diaMes(fim)}`;
}

/** Data ISO para "seg 16/11". */
export function rotuloDia(iso) {
  const [ano, mes, dia] = iso.split("-").map(Number);
  const d = new Date(ano, mes - 1, dia);
  return `${DIAS_SEMANA[d.getDay()]} ${String(dia).padStart(2, "0")}/${String(mes).padStart(2, "0")}`;
}

export function diaDoMes(iso) {
  return Number(iso.split("-")[2]);
}

export function mesCurto(iso) {
  return MES_CURTO[Number(iso.split("-")[1]) - 1];
}

export function isoHoje(somaDias = 0) {
  const d = new Date();
  d.setDate(d.getDate() + somaDias);
  return paraIso(d);
}

export function somarDias(iso, quantos) {
  const [ano, mes, dia] = iso.split("-").map(Number);
  return paraIso(new Date(ano, mes - 1, dia + quantos));
}

function paraIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Bytes em algo legível. O usuário lê backup em MB, não em 1404928. */
export function tamanhoLegivel(bytes) {
  const mb = bytes / (1024 * 1024);
  return mb >= 1 ? `${mb.toFixed(1)} MB` : `${Math.round(bytes / 1024)} KB`;
}

/** Instante ISO para "16/11/2026 20:51". */
export function dataLegivel(iso) {
  const d = new Date(iso);
  const data = d.toLocaleDateString("pt-BR");
  const hora = d.toLocaleTimeString("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${data} ${hora}`;
}

/** Chave de comparação: sem acento, só alfanumérico, minúsculo. */
export function chaveValor(texto) {
  return semAcento(texto).replace(/[^a-z0-9]/g, "");
}

export function semAcento(texto) {
  return texto
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .trim();
}
