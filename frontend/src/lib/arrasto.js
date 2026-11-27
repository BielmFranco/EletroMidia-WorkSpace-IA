// Onde o card cai quando o usuário solta.
//
// A conta mora aqui, fora do componente, porque é a parte que erra em
// silêncio: um índice trocado por um move o card para o lugar errado e o
// quadro ainda parece certo até alguém conferir a ordem.

/**
 * Índice de destino de um card dentro da coluna.
 *
 * @param {Array<{top:number, height:number}>} caixas  retângulos dos cards da
 *   coluna, na ordem em que estão na tela.
 * @param {number} y  posição vertical do cursor.
 * @param {number} origem  índice do card arrastado NESTA coluna, ou -1 quando
 *   ele vem de outra.
 */
export function indiceDestino(caixas, y, origem = -1) {
  let destino = caixas.findIndex((c) => y < c.top + c.height / 2);
  if (destino === -1) destino = caixas.length;

  // O card arrastado ainda está na lista enquanto o arrasto acontece. Tirá-lo
  // da conta deixa o índice igual ao que a API espera depois da remoção —
  // sem isto, arrastar um card para baixo o deixa uma posição acima do alvo.
  if (origem !== -1 && origem < destino) destino -= 1;
  return destino;
}

// Rolagem automática durante o arrasto.
//
// O arrasto nativo do navegador não rola um contêiner com overflow: com o
// quadro mais largo que a tela, o card ficava preso na borda e as colunas da
// direita eram inalcançáveis sem soltar o card. A tela passa a rolar sozinha
// quando o cursor entra numa faixa perto da borda.

/** Largura da faixa, em pixels, a partir da borda, onde a rolagem começa. */
export const ZONA_BORDA = 72;
/** Velocidade máxima, em pixels por quadro (~60 por segundo). */
export const VELOCIDADE_MAXIMA = 22;

/**
 * Quanto rolar neste quadro: negativo para trás, positivo para a frente,
 * zero fora das faixas das bordas.
 *
 * Cresce conforme o cursor se aproxima da borda — começar devagar deixa o
 * usuário mirar a coluna vizinha sem passar dela. Cursor já além da borda
 * (fora da área visível) rola na velocidade máxima.
 *
 * @param {number} posicao  coordenada do cursor no eixo (x ou y).
 * @param {number} inicio   borda inicial da área visível (left ou top).
 * @param {number} fim      borda final (right ou bottom).
 */
export function velocidadeBorda(
  posicao,
  inicio,
  fim,
  zona = ZONA_BORDA,
  maxima = VELOCIDADE_MAXIMA,
) {
  // Área menor que duas faixas: as faixas se cruzariam e a tela tremeria.
  const faixa = Math.min(zona, (fim - inicio) / 3);
  if (faixa <= 0) return 0;

  const proximidade = (distancia) =>
    Math.ceil(maxima * Math.min(1, (faixa - distancia) / faixa));

  const ateInicio = posicao - inicio;
  if (ateInicio < faixa) return -proximidade(Math.max(0, ateInicio));
  const ateFim = fim - posicao;
  if (ateFim < faixa) return proximidade(Math.max(0, ateFim));
  return 0;
}
