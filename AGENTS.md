# FiiO K11 R2R — investigação do M79

## Objetivo e segurança

- Ajustar pelo Mac o **volume local da saída ativa, PO ou LO SE (PRE)**, com mudança no visor e na saída analógica. Preservar volumes locais separados e a seleção PO ↔ LO SE sem LO fixo. O Mac continua vendo um único dispositivo de áudio. Ambiente macOS nativo, sem Windows, ESP32 ou analisador lógico.
- Escopo deste trabalho: firmware e protocolo/controles do próprio K11 R2R;
  interface gráfica ou integração de produto no Mac não fazem parte da entrega.
- **Risco:** a variante absoluta instalada neutraliza a atenuação UAC nas duas saídas USB; um comando com o Mac no máximo pode levar a saída ativa a **99**. Nível zero não foi confirmado como silêncio; mute ainda não foi validado de ponta a ponta. Mantenha fones e amplificador desconectados ou mutados nos testes iniciais.
- Cada gravação exige autorização explícita para **aquela imagem**. Compare modelo, endereço inicial, hash, faixa e páginas antes de apagar. Não há leitura independente da flash nem teste comprovado de recuperação; ACK não é verificação dos bytes.

## Estado confirmado e lacunas

| Evidência | Resultado |
| --- | --- |
| Firmware enviado mais recente | `M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex` foi autorizado e enviado com ACK `02 01`/`02 02`, sem leitura de volta; reinício e testes pendentes. A imagem anterior passou exercícios HID de saída, passos e leitura. Usuário testou volume no áudio de PO; LO SE não foi testado analogicamente. Mute fora do escopo. |
| Seleção de saída | Usuário confirmou duplo clique PO ↔ LO SE na variante relativa anterior. Os caminhos do menu OUT e da migração de LO fixo salvo passaram na emulação; não foram confirmados no aparelho. Não presumir que a troca foi novamente testada na imagem absoluta. |
| UAC | Diagnóstico I²C confirmou mensagens de volume chegando ao parser do GD32; o Mac expôs faixa L/R de `−63..0 dB`. A conversão absoluta proposta usa 64 valores inteiros para os níveis `0..99`; não são 100 posições independentes no Mac. |
| HID | O relatório Output ID `1`, payload `20 FF`, foi aceito por `2972:0099`, mas não incrementou o contador I²C no teste com controle positivo. Isso não descarta outros relatórios HID. |
| Testes offline | 86 testes de firmware passam, incluindo cenários repetidos entre variantes; quatro testes do modelo absoluto também passaram. USB, fila real, agendamento, visor físico e efeito analógico não são emulados de ponta a ponta. |

## Arquivos e endereços

- Originais: `K11 R2R M79 Firmware.zip` e `K11 R2R M79 Firmware/k11R2R_app1_m79.hex`; preservar ambos. O HEX é apenas a aplicação GD32, não backup do bootloader.
- Binário REA/Ghidra: `K11 R2R M79 Firmware/k11R2R_app1_m79.bin`, `raw-binary`, `arm`, `armv7e-m`, base `0x08008000`, reset `0x080081E0`, SHA-256 `9e57219906df6cc5008d376dfa3c4119322495efbe901e059db711cf5e300e5b`.
- Imagem absoluta enviada: faixa `0x08008000`–`0x080372BB`, 193.212 bytes, SHA-256 do HEX `4fa7cc0303ada12bd6171f026a20ef46b4d8201fe60c76d028c4d169613c8bbd`. [Notas técnicas](fiio-k11-r2r.md) detalham todas as variantes, endereços e observações.
- Diagnóstico enviado: `M79-ABSOLUTE-TRACE-PO-LO-OFFLINE-UNVERIFIED.hex`, SHA-256 `af59f893afaef77acbede4ecd2f8ab232551579226ad744f51a91e99308c2aa3`. O visor `HQDRIOS` indica hook, fila, despacho, resultado e estados; consultar as notas para interpretação.
- Correção PO enviada: `M79-ABSOLUTE-PO-FIX-OFFLINE-UNVERIFIED.hex`, SHA-256 `c0cce893afb70fcc300400bf1a40fdbd9f37e47e699c4bfaf1c00dedb03c9063`. Identifica PO por `& 3 == 0` e aceita a tela normal `0`; o usuário confirmou mudança no visor em PO.
- Curva Mac anterior: `M79-MAC-CURVE-PO-LO-OFFLINE-UNVERIFIED.hex`, SHA-256 `aa46fbb61b01ad870f333d2d5e74f4d9095068cb7f11c7fe129fec1a1819ec62`. Ajuste quadrático a três pontos medidos neste Mac, preservando correção PO; controle HID do visor confirmado em PO, efeito analógico não validado.
- Seleção remota enviada: `M79-REMOTE-OUTPUT-PO-LOSE-OFFLINE-UNVERIFIED.hex`, SHA-256 do HEX `1999231aee9cfb4c2e1401808aae97a2dfb9c77d04c3123cf071c58bee89b93b`, binário `1bde73a21e469df49edaf23bafced21862d27900e11d6f289af16c2b53e09f98`, 193.476 bytes `0x08008000`–`0x080373C3`, 95 páginas. ACK sem leitura; usuário confirmou HID→LO SE e HID→PO no visor. Helper `sa9312-select-output.swift` não valida imagem instalada nem lê estado.
- Toggle e passos enviados: `M79-REMOTE-TOGGLE-STEPS-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX `09984a189290eda884076b4aedd2c85968ce2c5646d10d9d0a226554a9b02b2e`, binário `e5a4778d9346e6317c7881b712cfc2176c661a7a218b31a51c506817dc97c92b`, 193.568 bytes `0x08008000`–`0x0803741F`, 95 páginas. ACK sem leitura; reinício e testes físicos pendentes.
- Leitura enviada: `M79-READBACK-PROTOTYPE-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX `4b6af19d06bff8beaa988c1f355477fe9318e1429866f43aac5a9dd8704b1965`, binário `df3a70db7585645791ea5582cbc860c45d48e31bc5e56009112c86d86235d973`, 193.684 bytes `0x08008000`–`0x08037493`, 95 páginas. ACK sem leitura; leitura única do GD32 expirou e usuário informou travamento. Depois de desligar e religar, usuário confirmou que voltou a funcionar. Não repetir leitura sem investigar.
- Leitura com guarda enviada: `M79-READBACK-DIRECTION-GUARD-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX `d1dccb7172f099e4d0aa2e6b2e78d416f32ecc638efd82f8c7af63013ca063b8`, binário `9195d6a89a57cf2f3164d55dff0fdb6b7cd8e1483ccdf04c8e531c44e4744ba9`, 193.884 bytes `0x08008000`–`0x0803755B`, 95 páginas. ACK sem leitura. Leitura retornou `4B 31 01 1C 63 63 02 65`; usuário confirmou volume 99 e relatou `E 23`/travamento; voltou após reinício. Offline, `E 23` foi identificado como tratamento fatal do vetor I2C1_ER. AERR/NACK no último byte é hipótese forte, não flag observada; não repetir sem investigação.
- Leitura com NACK enviada: `M79-READBACK-NACK-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX `b783f01a81223b06b68b311464f512a0c479dbcdab39aadf43652d8f4f0a045a`, binário `94bb417c1ede2eaafa7cd70158cca8c5fe07ac5e436f09b35cebbb02e7ab0f9a`, 194.096 bytes `0x08008000`–`0x0803762F`, 95 páginas. ACK sem leitura; leitura retornou `4B 31 01 1C 63 63 02 65`, interpretação PO e volumes 99, mas funcionamento após leitura ainda precisa de confirmação do usuário. Tratamento NACK é experimental.
- HID somente e volume exato enviada: `M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX `35f591429a9a06cde6d45ead2fe1cdea23c8b46d623d6bc006a83bf261921666`, binário `c4d9e854e020f9651e701d33e510de603f3e04c150ecdd5203f8aa71f4cdc0dd`, 194.140 bytes `0x08008000`–`0x0803765B`, 95 páginas. ACK sem leitura; reinício/testes físicos pendentes. Introduz `7F NN` para nível `0..99`, remove ação do volume UAC no GD32; slider macOS deve continuar visível porque o descritor SA9312L não mudou. `sa9312-select-output.swift --installed-exact-volume-candidate set N` e `sa9312-readback-probe.swift --installed-exact-volume-candidate` são os helpers, sem verificar imagem instalada.
- Receptor I²C `0x08017C68`, parser `0x0801302C`, volume `0x20`/`0x21`, mute `0x22`. A fila da interface tem handle em `0x20000390`; `0x08009DB0` trata eventos; `0x08014974` compõe o visor. Eventos internos não são comandos HID.

## Desenvolvimento e atualização

- Código comum e relativo em `m79-lo-se-hooks.s`, absoluto em `m79-absolute-hooks.s`; instrumentações em `m79-i2c-diagnostic.s` e `m79-volume-trace.s`. `test_m79_lo_se.py` confere hash e bytes originais, monta os hooks e executa Unicorn. Use `python test_m79_lo_se.py -v`, com `unicorn` e LLVM; `LLVM_BIN` substitui `/opt/homebrew/opt/llvm/bin`.
- Geração em caminho novo, após testes e round-trip Intel HEX: `--emit-candidate`, `--emit-diagnostic`, `--emit-volume-trace`, `--emit-absolute`, `--emit-absolute-trace`, `--emit-absolute-po-fix` ou `--emit-macos-curve`. Preservar as imagens existentes.
- `fiio-iap.swift` é o gravador macOS nativo. Sua whitelist de tamanho/hash deve corresponder **exatamente** ao binário autorizado; `--query` é consulta somente leitura. Referências adicionais: executável do ZIP M79 e `kflasher/`. O exemplo público da GigaDevice usa layouts diferentes para os comandos `02` e `03` apesar do mesmo VID/PID.
