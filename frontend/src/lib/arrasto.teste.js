import { describe, expect, it } from "vitest";

import { indiceDestino } from "./arrasto.js";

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
