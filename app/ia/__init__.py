"""Assistente de IA (Gemini).

Nasce desligado. Só funciona com `AIDM_IA_HABILITADA=true` e uma chave de API —
sem chave, continua desligado mesmo com a variável ligada. Enquanto desligado,
nenhum dado sai da máquina.

Nesta fase (6a) o assistente só consulta: o modelo recebe apenas ferramentas de
leitura. Alterar/mover/criar virá como proposta com aprovação do usuário (6b);
o modelo nunca executa nada direto.
"""
