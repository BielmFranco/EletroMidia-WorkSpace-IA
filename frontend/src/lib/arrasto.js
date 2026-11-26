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
