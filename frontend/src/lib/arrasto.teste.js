import { describe, expect, it } from "vitest";

import { VELOCIDADE_MAXIMA, ZONA_BORDA, indiceDestino, velocidadeBorda } from "./arrasto.js";

// Três cards de 100px de altura, colados: 0–100, 100–200, 200–300.
const CAIXAS = [
  { top: 0, height: 100 },
  { top: 100, height: 100 },
  { top: 200, height: 100 },
];

describe("índice de destino do arrasto", () => {
  it("solta antes do card cuja metade de cima recebeu o cursor", () => {
    expect(indiceDestino(CAIXAS, 10)).toBe(0);
    expect(indiceDestino(CAIXAS, 120)).toBe(1);
    expect(indiceDestino(CAIXAS, 210)).toBe(2);
  });

  it("passar da metade do card joga para depois dele", () => {
    expect(indiceDestino(CAIXAS, 60)).toBe(1);
    expect(indiceDestino(CAIXAS, 160)).toBe(2);
  });

  it("abaixo de todos vai para o fim", () => {
    expect(indiceDestino(CAIXAS, 999)).toBe(3);
  });

  it("coluna vazia recebe no índice zero", () => {
    expect(indiceDestino([], 50)).toBe(0);
  });

  // O caso que erra em silêncio: o card arrastado ainda está na lista
  // enquanto o arrasto acontece, então contá-lo deixaria o destino uma
  // posição acima do que o usuário viu.
  it("descer na mesma coluna desconta o próprio card", () => {
    expect(indiceDestino(CAIXAS, 260, 0)).toBe(2);
  });

  it("subir na mesma coluna não desconta nada", () => {
    expect(indiceDestino(CAIXAS, 10, 2)).toBe(0);
  });

  it("vindo de outra coluna, nada é descontado", () => {
    expect(indiceDestino(CAIXAS, 260, -1)).toBe(3);
  });

  it("soltar no mesmo lugar devolve a posição de origem", () => {
    expect(indiceDestino(CAIXAS, 120, 1)).toBe(1);
  });
});

// Quadro visível de 0 a 1000 px na horizontal.
describe("rolagem automática ao arrastar", () => {
  it("no meio do quadro não rola", () => {
    expect(velocidadeBorda(500, 0, 1000)).toBe(0);
  });

  it("perto da borda direita rola para a frente; da esquerda, para trás", () => {
    expect(velocidadeBorda(990, 0, 1000)).toBeGreaterThan(0);
    expect(velocidadeBorda(10, 0, 1000)).toBeLessThan(0);
  });

  it("começa devagar e acelera conforme encosta na borda", () => {
    const longe = velocidadeBorda(1000 - ZONA_BORDA + 5, 0, 1000);
    const perto = velocidadeBorda(1000 - 5, 0, 1000);
    expect(longe).toBeGreaterThan(0);
    expect(perto).toBeGreaterThan(longe);
  });

  // O card arrastado para fora da tela tem de continuar levando o quadro.
  it("além da borda rola na velocidade máxima", () => {
    expect(velocidadeBorda(1200, 0, 1000)).toBe(VELOCIDADE_MAXIMA);
    expect(velocidadeBorda(-50, 0, 1000)).toBe(-VELOCIDADE_MAXIMA);
  });

  it("fora da faixa, nem um pixel antes", () => {
    expect(velocidadeBorda(1000 - ZONA_BORDA, 0, 1000)).toBe(0);
    expect(velocidadeBorda(ZONA_BORDA, 0, 1000)).toBe(0);
  });

  // Coluna baixa: duas faixas inteiras se cruzariam e a tela tremeria indo e
  // voltando. A faixa encolhe para caber.
  it("em área estreita as faixas não se cruzam", () => {
    expect(velocidadeBorda(50, 0, 100)).toBe(0);
    expect(velocidadeBorda(5, 0, 100)).toBeLessThan(0);
    expect(velocidadeBorda(95, 0, 100)).toBeGreaterThan(0);
  });
});
