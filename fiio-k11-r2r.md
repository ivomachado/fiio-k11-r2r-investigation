# FiiO K11 R2R — M79

[Comandos HID de controle](CONTROLE-HID.md): uso do helper, quadros,
comportamento de seleção, alternância e passos, e limitações.

**Critério atual:** controlar pelo Mac o volume local da saída ativa, **PO ou LO SE (PRE)**, com mudança no visor e na saída analógica, mantendo os dois volumes independentes e pulando LO fixo. A atenuação USB sem mudança local não basta. O ambiente é macOS nativo, sem ESP32 nem analisador lógico. Cada nova gravação exige autorização específica.

## Situação atual

O candidato absoluto anterior foi testado no aparelho: o usuário confirmou
mudança do volume local no visor em **LO SE** e, depois da correção, em
**PO**. Na curva Mac, o comando HID de volume alterou o visor de PO para 6.
O firmware mais recente `M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex`
foi enviado com ACKs `02 01`/`02 02`, sem leitura de volta; aguarda reinício
e testes. Na imagem anterior, seleção, toggle e passos foram exercitados e
conferidos por leitura de estado. O usuário testou o volume no áudio de PO;
o efeito analógico em LO SE é considerado provável por ele, mas não foi
testado. Mute está fora do escopo atual.
Os relatos e números dos testes mais antigos abaixo
fazem parte do histórico e não substituem este estado.

## Artefato analisado

- [Pacote oficial FiiO M79](https://forum.fiio.com/note/showNoteContent.do?id=202507021516543962607), salvo como `K11 R2R M79 Firmware.zip`, SHA-256 `9b015a34d3efccdc1d46d493f7acb6d05f3233cd56463a3ae473acc8dd16f3fe`.
- Membro `k11R2R_app1_m79.hex`, SHA-256 `ee72f45a9afa37c126722acbb3248e3be5ca83f2b1e27af29b040db03c973c2e`. É a aplicação do GD32, não um backup do bootloader.
- Imagem derivada `k11R2R_app1_m79.bin`, SHA-256 `9e57219906df6cc5008d376dfa3c4119322495efbe901e059db711cf5e300e5b`. No REA: `format: "raw-binary"`, `architecture: "arm"`, `architecture_variant: "armv7e-m"`, `base_address: "0x08008000"`, `provider_id: "ghidra"`. Código de reset em `0x080081E0`.

## Evidência já obtida

| Caminho | Resultado |
| --- | --- |
| UAC 2.0 em `2972:0099` | Volume por canal; CoreAudio expõe mestre virtual gravável. No firmware original, baixou o som sem mudar o volume local. Depois, o diagnóstico confirmou mensagens UAC no parser GD32. |
| HID em modo normal | Output ID `1`, payload `20 FF`, foi aceito pelo macOS, mas não produziu recepção I²C detectada no teste diagnóstico com controle positivo. Não descarta outros relatórios HID. |
| I²C no M79 | Receptor `0x08017C68`; parser `0x0801302C`; `0x20` e `0x21` atualizam o estado de volume do PC, `0x22` trata mute. I²C1 configurado a 100 kHz, endereço de 7 bits `0x6B`. |
| Knob no M79 | `0x0C` baixa e `0x0D` sobe. A tarefa lê a fila cujo handle fica em `0x20000390` e chama `0x08009DB0`; `0x08014974` compõe o visor. Esses eventos são internos, não comandos USB verificados. |
| [UniDesk](https://github.com/ivomachado/unidesk/blob/main/firmware/main/fiio_control.cpp) | O ESP32 simulava o encoder por quadratura. É a referência do efeito esperado no aparelho. |

## Investigação do HID e da EEPROM SA9312L

- O protocolo de leitura do atualizador Q11, analisado offline, usa endereço
  I²C `0xA0` fixo. Uma leitura no K11 pelo HID normal `2972:0099` retornou
  resposta válida iniciada por `WTC`. Foram lidos 32 KiB duas vezes, sem
  comandos de escrita ou apagamento: `sa9312-k11-eeprom-read1.bin` e
  `sa9312-k11-eeprom-read2.bin` são idênticos, SHA-256
  `71c0fd882d40cafd5435a0c08438bd420f09264c81c37fb82660c799dacb4605`.
  Isso não estabelece a capacidade física da EEPROM nem prova que uma
  leitura a outro endereço I²C seja segura.
- Investigação adicional, somente leitura no mesmo alvo `0xA0`: duas leituras
  completas de `0x8000..0xffff` e uma nova leitura de `0x0000..0x7fff` são
  idênticas, byte por byte, às duas leituras anteriores; todas têm 32.768
  bytes e o SHA-256 acima. As metades de 16 KiB do dump inferior diferem.
  `sa9312-k11-eeprom-address-space-64k.bin` concatena uma leitura inferior e
  uma superior, SHA-256
  `0e13912ffab448508280fc567c801ecb5416771b84f34504af54b2d7a60ccb05`.
  Os arquivos superiores são `sa9312-k11-eeprom-upper-read1.bin` e
  `sa9312-k11-eeprom-upper-read2.bin`; a leitura inferior adicional é
  `sa9312-k11-eeprom-lower-current.bin`.
  O espelhamento observado é compatível com truncamento do endereço ou
  espelhamento no dispositivo, mas não identifica onde ocorre nem demonstra
  capacidade física, conteúdo além do espaço endereçado, ou restauração.
  As leituras aleatórias usam tráfego de posicionamento do ponteiro I²C,
  não comandos de escrita de dados ou apagamento.
- Posteriormente, o usuário relatou um travamento que acredita ter ocorrido
  durante alguma leitura da EEPROM; o aparelho voltou a funcionar após
  desligar e ligar. A causa e a operação exata não foram confirmadas.
  Suspender novas leituras e gravações até investigar o travamento.
- Esclarecimento posterior do usuário: o travamento ocorreu aparentemente
  sozinho, os botões deixaram de responder, mas o áudio continuou funcionando.
  Não há registro suficiente para relacionar o instante do travamento a um
  comando específico ou comprovar que ocorreu durante uma leitura.
- Na investigação com o aparelho travado, o macOS ainda listava o K11 como
  saída USB padrão e o processo `FiioController` estava aberto. O código-fonte
  local do controlador agenda uma consulta de estado a cada dois segundos
  enquanto a saída está ativa; cada ação cria novo transporte, cujo preflight
  lê oito bytes da EEPROM em `0xA0`, seguido pela leitura de estado do GD32
  em `0xD6`. Após falha o código interrompe consultas automáticas. Portanto,
  não se pode assumir ausência de tráfego de leitura enquanto o app estiver
  aberto. A versão instalada tinha hash diferente do executável em
  `.build/release`, e seu comportamento não foi comprovado por captura;
  tampouco há evidência de qual operação, se alguma, causou o travamento.
  O usuário fechou o app antes de um teste de referência sem consultas.
  Os símbolos do executável instalado incluem `Model.refresh`,
  `FiioHID.prepare`, `FiioProtocol.preflight` e `FiioProtocol.readState`;
  a presença de símbolos, isoladamente, não demonstra a frequência, os bytes
  enviados ou a execução dessas rotinas durante o incidente.
- O usuário informou em seguida que, com o app fechado, o aparelho não travou
  no período observado; a duração não foi registrada. É uma referência útil,
  mas não uma prova de estabilidade nem de que o app causou o travamento.
  Os testes offline `test_gd32_i2c_error_irq`,
  `test_gd32_i2c_nack_experiment` e `test_m79_hid_only_volume` passaram:
  155 testes contabilizados, inclusive cenários herdados/repetidos. Não
  simulam os tempos físicos ou todas as ordens possíveis das interrupções.
- Defeito comprovado offline na proteção da variante HID-only: se o ponteiro
  de transmissão estiver nulo e ocorrerem 16 interrupções de transmissor sem
  progresso no cenário modelado, o guarda desabilita `BUFIE`; uma interrupção
  STOP injetada posteriormente não o reabilita. O teste
  `test_hid_only_guard_latch.py` caracteriza isso na imagem gerada com as
  mesmas opções da variante, sem simular entrega real de interrupções.
  Não se sabe se o ponteiro ficou nulo no aparelho, se o guarda disparou, ou
  se esse defeito explica o congelamento dos botões. Simplesmente remover o
  guarda poderia trazer de volta a tempestade de interrupções original;
  nenhuma correção física ou imagem nova foi validada.
- Com o app fechado, foi adicionada ao helper a opção `--state-only`, que
  envia uma única leitura de estado ao GD32 sem o preflight da EEPROM, sem
  repetição automática. Uma chamada retornou quadro válido
  `4B 31 01 1C 2D 18 02 50`: PO, volume PO 45, LO SE 24, entrada 2. O
  resultado confirma apenas essa resposta; o funcionamento dos botões após
  a chamada foi confirmado pelo usuário. Uma sequência posterior de dez
  leituras isoladas do GD32, separadas por dois segundos e sem preflight da
  EEPROM, retornou dez quadros válidos iguais; funcionamento dos botões após
  essa sequência e estabilidade prolongada ainda aguardam confirmação. O helper
  confere o descritor mas não verifica qual imagem está instalada.
- A pedido do usuário, `exercise_fiiocontroller_pattern.py` executou 20
  ciclos em PO alternando 46 e 45. Cada ciclo usou preflight de leitura da
  EEPROM antes do comando de volume e antes da leitura do GD32, aguardou
  150 ms entre comando e consulta e cerca de dois segundos entre ciclos.
  Todas as respostas e os volumes lidos foram os esperados; terminou em 46.
  A sequência aproxima o código-fonte do FiioController, mas não reproduz
  necessariamente o binário instalado ou seu agendamento. O funcionamento
  dos botões após esse teste foi confirmado pelo usuário.
- Posteriormente, `exercise_fiiocontroller_poll.py` fez 120 consultas com
  preflight da EEPROM e leitura do GD32, aproximadamente a cada dois segundos
  (cerca de quatro minutos), sem comandos de volume. Todas retornaram PO 38;
  esse resultado não demonstra que o visor e os botões permaneciam ativos,
  nem reproduz perfeitamente a execução do app instalado.
- O usuário confirmou que os botões permaneciam funcionais após as 120
  consultas e abriu o FiioController. Posteriormente pediu uma mudança de
  volume: o preflight de EEPROM expirou (sequência `0x71`), portanto o
  helper não enviou o comando de volume. A pedido do usuário o aplicativo
  foi encerrado e o processo não estava mais presente; uma nova tentativa
  única teve o mesmo timeout no preflight, novamente sem enviar o comando
  de volume. Isso não distingue um estado travado do dispositivo de falha
  no caminho HID/I²C; não há confirmação física contemporânea.
  O usuário posteriormente confirmou que os botões estavam travados e
  reiniciou o aparelho. A pedido dele, o próprio FiioController foi aberto
  novamente, sem executar helpers concorrentes, para observar a reprodução.
  O usuário relatou novo travamento dos botões com o app aberto; nenhuma
  consulta dos helpers foi executada em paralelo nessa observação. O app foi
  aberto às 16:39:19 e estava havia aproximadamente 3h53 em execução quando
  se colheu amostra de dois segundos; isso não informa quando ocorreu a falha
  ou por quanto tempo o Mac/aparelho esteve ativo. O macOS ainda enumerava
  áudio USB como saída padrão. A amostra do processo não mostrou consulta HID
  ativa naquele instante; é apenas uma amostra, não histórico. Os logs mostram
  uma notificação de despertar da tela antes da inspeção, sem estabelecer
  relação causal. O app foi então encerrado sem reiniciar o K11; nenhuma nova
  consulta foi enviada após esse encerramento.
- Em 23/12, com o app fechado e a pedido do usuário, foi iniciada bateria de
  consultas aproximadamente a cada 2 s e comandos de volume/saída com pelo
  menos 30 s entre ações. Uma primeira execução terminou após 60 leituras
  por timeout de 120 s do processo, sem erro observado; a saída estava em
  LO SE. Na execução seguinte, após 86 leituras completas e cinco ações
  validadas, a consulta seguinte respondeu ao preflight EEPROM `0xA0` com
  `WTC`, mas a leitura de estado GD32 `0xD6`, sequência `0x72`, expirou.
  O processo encerrou sem repetir ou enviar comandos de restauração.
  Último estado válido: LO SE, PO 43, LO SE 39. Não é confirmação de
  travamento dos controles físicos; a resposta anterior da EEPROM prova
  apenas aquele preflight, não o estado posterior da ponte ou do barramento.
  O usuário confirmou em seguida que os botões estavam travados. O visor
  físico e o áudio nesse momento não foram registrados. A falha ocorreu com
  o FiioController fechado; portanto o app não é necessário para reproduzi-la.
  Em teste offline adicional (`test_hid_only_delayed_nack.py`), um AERR entregue
  ao IRQ de erro depois de mais de dez eventos de carga do transmissor segue
  o caminho fatal original, apesar de a leitura experimental ter oito bytes.
  Esses eventos foram injetados manualmente; não há captura mostrando que essa
  ordem possa ocorrer ou tenha ocorrido no aparelho, e o caminho fatal antes
  observado exibiu `E 23`. Não confundir essa hipótese com diagnóstico da falha.
  Outro teste offline (`test_hid_only_irq_order.py`) injeta AERR tratado no
  IRQ de eventos, STOP e depois um IRQ de erro vazio: a variante encaminha
  este último ao handler fatal, pois o marcador já foi limpo pelo STOP.
  Não foi demonstrado que o NVIC entregue essa ordem no aparelho; o teste
  identifica uma lacuna na máquina de estados, não a causa comprovada.
  A análise da inicialização original em `0x08016d84` mostra chamadas à
  rotina de configuração NVIC para IRQ 33 com argumentos `(33,1,0)` e
  IRQ 34 com `(34,2,0)`. A interpretação exata da prioridade/preempção no
  instante da falha depende do agrupamento e de alterações posteriores não
  verificadas. No modelo, 32 eventos TBE adicionais durante transmissão
  fazem o contador ultrapassar dez sem disparar o guarda projetado para
  modo ocioso; o teste passa, mas não prova que o periférico físico possa
  gerar tal sequência nem que exista tempestade de interrupções no K11.
  Evidências estáticas: `rea-i2c-irq-priority-evidence.json`.
  Revisão adicional da inicialização original `0x080110a0` mostra chamada
  para configurar AIRCR em `0x300` antes da inicialização do I²C1; para esse
  agrupamento, a rotina NVIC gera prioridades `0x10` para IRQ 33 (eventos)
  e `0x20` para IRQ 34 (erro). Isso dá precedência ao IRQ de eventos, se
  essa configuração continuar vigente; não é evidência de reentrada ou
  das flags no travamento. A busca de referências está sujeita às lacunas
  do Ghidra. Evidências: `rea-nvic-startup-evidence.json`.
  No caminho ideal modelado de 500 leituras, AERR no IRQ de eventos seguido
  de STOP retorna os quatro bytes de estado do driver ao mesmo valor a cada
  ciclo. Isso não descarta acúmulo em outros recursos, outras sequências,
  comportamento real do periférico ou corrupção em outros pontos.
- **Hipótese de starvation por STOP pendente:** executando a imagem
  HID-only em Unicorn, depois de armar e transmitir o estado, vinte entradas
  artificiais do IRQ de eventos com `STOP` e sem `AERR` não executam a
  sequência de limpeza de STOP; endereço permanece 1, modo transmissor 0,
  marcador `0xa6` e interrupções habilitadas. Um modelo adicional injeta cem
  entradas iguais e depois fornece `AERR|STOP` ao IRQ de eventos; nesse caso
  ele próprio processa AERR e retorna ao estado ocioso. Assim, a prioridade
  maior do IRQ de eventos **não demonstra starvation permanente**: basta que
  AERR se torne visível para que esse caminho o trate. A hipótese dependeria
  de STOP permanecer pendente sem AERR visível ou de outra condição ainda não
  demonstrada. Não foi observado que STOP sozinho ocorra ou permaneça
  pendente após leitura real.
  Contraprova importante: no mesmo modelo, quando `STOP|AERR|TBE` aparecem
  juntos no IRQ de eventos, o handler limpa STOP e retorna ao estado ocioso.
  O [manual GD32F30x rev. 3.5](https://download.gigadevice.com/User_Manual/GD32F30x_User_Manual_Rev3.5.pdf),
  §§18.3.7 e 18.4, descreve AERR na conclusão da transmissão, STPDET em modo
  escravo e a sequência de limpeza de STOP. O diagrama de transmissão não
  estabelece a ordem fina das flags observada pelo CPU deste aparelho. Logo,
  essa é uma hipótese testada offline, não a causa estabelecida.
  O caminho fatal chama `0x0800f814` para mostrar o texto, mas essa função
  não desenha se `0x200003f0` já for diferente de zero. No handler fatal,
  essa mesma flag é ajustada depois da tentativa de exibição. Portanto, um
  visor com volume normal não exclui absolutamente o caminho fatal; não há
  observação da flag no incidente nem evidência de que estivesse ativa.
  Evidências: `rea-fatal-display-evidence.json`.
- **Candidato offline para IRQ de erro já pendente:** a variante
  `M79-HID-ONLY-LATE-IRQ-OFFLINE-UNVERIFIED.hex` modifica apenas o caminho de
  status na imagem HID-only. Quando o IRQ de eventos trata `AERR|STOP` e o
  bit de pendência do IRQ 34 em `NVIC_ISPR1` (`0xE000E204`, bit 2) já está
  ativo, deixa o marcador `0xa8`; um IRQ de erro posterior com `STAT0` sem
  nenhum erro consome esse marcador e retorna uma vez. Se houver qualquer
  erro presente, ou pendência sem marcador, segue o handler fatal original.
  Arquivo com 194.172 bytes em `0x08008000`–`0x0803767B`; SHA-256 do HEX
  `243c4b547e103d850112f25dc9886b85098e3570a897ba64a02b36a643a9eefd`,
  binário `db94c39396d192dd102b6cd4126d18d38368cd7e139980b30e999575aee5866f`.
  Testes de geração: 86 do núcleo e 55 da suíte incluindo cenários novos,
  todos passaram; `test_original_hid_only_binary_is_unchanged` confirma que
  a imagem enviada anteriormente permanece com hash `c4d9e854…`.
  `test_hid_only_late_irq_experiment.py` passa a permitir `NVIC_ISPR1`
  simulado e cobre erro pendente vazio, ausência de pendência, BERR,
  recuperação da leitura seguinte e regressões de volume/controles.
  **Limites:** o bit de pendência e os registradores são injetados; não é
  modelo de NVIC, temporização ou I²C físico. A hipótese ainda não foi
  observada no aparelho. O defeito do guarda que desliga `BUFIE` continua na
  imagem e não é corrigido por esse delta.
  **Gravação:** após autorização explícita para essa imagem, o binário foi
  decodificado do HEX (mesmo SHA-256) e gravado pelo `fiio-iap.swift`, cuja
  whitelist foi ajustada para 194.172 bytes e hash `db94c393…`. O bootloader
  `28e9:028b` confirmou endereço mínimo `0x08008000`, relatórios 64/17 e 95
  páginas; apagamento respondeu `02 01` e envio completo `02 02`, sem leitura
  independente. Reinício e validação física pendentes.
  **Primeiro teste físico pós-gravação:** após reinício, com o FiioController
  fechado, a bateria só de leituras completou 1.180 consultas válidas a PO 30,
  aproximadamente 2 s entre consultas, e parou na 1.181ª com
  `invalid-status-frame`: houve resposta com sequência `0x72` e oito bytes, mas
  o conteúdo não passou na validação de assinatura/checksum/faixas. O helper
  não imprimia os bytes inválidos nesse modo; agora inclui o quadro na
  mensagem de erro e o teste parou na 874ª com os oito bytes
  `57 57 57 57 57 57 57 57`. O valor `0x57` coincide com o caractere `W` do
  cabeçalho `WTC` da EEPROM, mas não foi estabelecido se os bytes vieram do
  buffer da leitura anterior ou de outro estado. O usuário confirmou que os
  botões continuavam respondendo após essa segunda parada.
  **Execução longa posterior:** com o app fechado, nova bateria de leituras a
  ~2 s rodou de 20:57:44 a 23:11:20 (2h13m36s), completando 3.999 leituras
  válidas sem timeout nem quadro malformado; foi encerrada pelo usuário por
  SIGTERM. O estado reportado variou durante o teste (PO 33/35/32/34/35,
  depois LO SE 20), compatível com alterações externas, não com comandos do
  script. O script não detecta travamento físico se as respostas HID
  continuarem chegando; a confirmação física foi do usuário nos pontos
  intermediários. Esse resultado é evidência encorajadora para a hipótese do
  IRQ atrasado, mas não prova ausência futura do problema nem substitui uma
  caracterização completa do periférico I²C físico.
- Após reinício e com o FiioController fechado, foi executado teste somente
  de leitura a cada dois segundos, sem comandos de volume/saída: 70 consultas
  completas retornaram LO SE 36; a 71ª expirou no GD32, sequência `0x72`.
  O preflight EEPROM `0x71` teve sucesso nessa mesma consulta, conforme o
  fluxo do helper, embora o modo `--active-only` não imprima o quadro bruto.
  O teste terminou sem repetição. Isso mostra que comandos remotos de volume
  ou saída não são necessários para reproduzir o timeout; não exclui ações
  físicas ou outras atividades internas e ainda requer confirmação do estado
  dos botões.
- Um teste posterior limitado completou 70 leituras; o usuário confirmou
  os botões funcionais. Na sequência contínua seguinte, 304 leituras passaram
  e a 305ª expirou no GD32 após preflight EEPROM bem-sucedido. O script não
  enviou comandos de volume ou saída, mas o volume reportado mudou durante
  o teste (38 → 32 → 27 → 24 → 25); a origem das alterações é desconhecida.
  Logo não se pode classificar esta execução como sem mudanças físicas ou
  externas de volume, e o estado dos botões após a falha está pendente.
  Após o segundo timeout, sem novos relatórios HID, o macOS ainda listava
  o K11 como dispositivo de áudio USB padrão a 48 kHz e o registro USB como
  ativo; isso não comprova reprodução audível nem funcionamento dos botões.
  O log do app registra uma notificação de suspensão da tela às 16:13:51
  e seu encerramento às 16:22:27, mas não registra as transações nem o
  instante da falha; não se pode inferir causalidade.
- Reanálise offline do handler original `0x08016FD4` foi exportada em
  `rea-i2c-handler-evidence.json`. Em modo transmissor ele avança o índice
  de transmissão em eventos de buffer e o reinicia ao tratar AERR; isso não
  registra quais flags ocorreram no travamento físico.
- Notas públicas do Fosi DS2 relatam EEPROM de 32 KiB e endereçamento
  com volta em `0x8000` naquele produto, e recomendam acesso físico para
  recuperação independente; isso não identifica o componente do K11 nem
  comprova que esse procedimento funcione nele. Não há recuperação do K11
  demonstrada e não foi enviado comando de programação.
- `sa9312-eeprom-probe.swift` e `sa9312-eeprom-read.swift` reproduzem as
  leituras restritas a `0xA0`; o leitor ignora relatórios não solicitados de
  sequência zero e verifica sequência e tamanho. A imagem de análise
  `sa9312-k11-code-offset5.bin`, sem os cinco bytes iniciais do invólucro,
  tem SHA-256 `42e0fc7403d9d62bea8ea2c75a0c4e81b95ce82fa28e5ce259d50dd429a5fa5e`.
  Não é uma imagem autorizada para gravação.
- **Evento HID não solicitado (análise inicial):** o descritor HID expõe um
  endpoint de interrupção de entrada `0x81` (32 bytes, intervalo 4 ms);
  comandos do host chegam por `SET_REPORT` no controle. No binário 8051, os
  handlers de `0x11`/`0x12` copiam a requisição para `D140`–`D155`, disparam o
  I²C ao GD32 e o laço principal (`0x25DC` em diante) só prepara buffer de
  resposta/`D107`–`D108` quando uma operação pendente termina, empacotando a
  sequência e o tamanho do pedido. Não identifiquei caminho espontâneo da
  ponte lendo o GD32 ou enfileirando relatório de entrada sem pedido do host;
  a busca não é prova de ausência. Como o GD32 é escravo I²C e não fala USB
  diretamente, um evento não solicitado exigiria um mecanismo da SA9312
  (IRQ/GPIO do GD32 ou polling periódico) inexistente ou não documentado no
  que foi analisado, ou alterar a EEPROM da ponte, sem restauração comprovada.
  No lado do Mac, o callback de input reports já existe; a limitação está na
  ponte e no GD32. Portanto, é possível em tese no HID, mas não demonstrado
  nesta firmware; o polling continua necessário.
- Na análise 8051 dessa imagem, o código configura transações I²C para
  `0xD6`, consistente com o endereço GD32 `0x6B` de 7 bits. Isso não prova
  que o host possa escolher esse endereço nem ler o estado local.
- Para explorar a interrupção em `0x0036`, uma cópia temporária teve apenas
  o vetor de reset redirecionado para essa posição; SHA-256
  `8d7fb5ad78e4d80a4d43a58db03c14bf278ce7c45c38ca013cec56054dd9effa`.
  A cópia modificada serve só à análise.
- **Despacho HID encontrado offline:** em `0x07f4`–`0x0821`, selector `0x12`
  copia os cinco bytes seguintes, sem comparação explícita com `0xA0`, aos
  registradores `D140`–`D144`, inicia a operação com `D155=0x80` e marca
  leitura pendente. O laço principal em `0x1057` espera `D155` liberar e
  copia bytes de `D145` para a resposta HID, com sequência e tamanho. Isso
  explica a leitura observada da EEPROM; a semântica exata do controlador e
  operações sobre outros alvos ainda não foram comprovadas fisicamente.
- O selector `0x11`, em `0x079c`–`0x07f1`, copia os mesmos cinco campos,
  alimenta `D145` com os bytes seguintes e inicia a operação. Há uma
  comparação do byte do alvo com o valor em código `0x1135` (`0xFF`), não
  uma comparação com `0xA0`; não inferir que qualquer combinação seja
  segura. O próprio firmware usa `D140=0x98`, `D141=0xD6`, `D142=0x20`
  e `D144=1` para escrever um valor associado ao volume UAC no GD32. Isso
  sugere um comando HID de escrita para o GD32, mas o caminho completo pelo
  host e o efeito sobre a variante instalada exigem observação física; a
  concorrência I²C também não está demonstrada.
- Com fones e amplificador desconectados, foi enviado uma única vez pelo
  `sa9312-gd32-volume-probe.swift` o relatório fixo
  `01 72 11 98 D6 20 00 01 30 00 00 00 00 00 00 00`. Antes dele, o controle
  positivo de leitura EEPROM `0xA0` retornou `WTC` e sequência `0x71`.
  O teste foi aceito pelo IOHID e retornou sequência `0x72`, tamanho zero.
  Isso confirma uma resposta do protocolo, **não** ACK I²C, execução no GD32,
  mudança no visor ou efeito analógico. A previsão inicial de nível 6 para
  `0x30` estava errada: o parser GD32 primeiro nega o byte módulo 256 e limita
  o resultado. Assim `0x30` resulta em atenuação limitada, e o hook absoluto
  limita novamente a 63, prevendo nível 0. Para atenuação 48, o byte é `0xD0`
  (−48 em complemento de dois), cuja previsão com a curva é nível 6.
  O usuário informou depois que o visor não mudou e a saída estava em PO;
  nível no visor era 0. Ao aumentar o volume pelo Mac em seguida, confirmou
  que o visor reagiu, como controle positivo do caminho UAC. Uma segunda
  tentativa idêntica foi enviada após esse controle, com nova resposta HID
  sequência `0x72`/tamanho zero; o usuário confirmou que o visor voltou a 0.
  Isso apoia o caminho HID→I²C→GD32→visor, embora o efeito analógico não tenha
  sido medido. Uma terceira tentativa usou `0xD0`, com controle EEPROM e
  resposta HID válidos; o usuário confirmou que o visor de PO passou a **6**,
  valor previsto. O script agora é limitado a esse novo valor fixo, sem
  parâmetro arbitrário. O controle via HID não mudou o controle UAC do Mac
  por meio de uma chamada do script; a independência visual do slider e o
  efeito analógico continuam sem confirmação específica.
  Uma resposta HID não demonstra que houve transação I²C.
- O driver GD32 `0x08016fd4` tem modos de transmissão e recepção; a
  recepção entrega bytes ao callback `0x08017c68`. Uma leitura de EEPROM
  pode incluir fase de escrita de endereço, portanto trocar `0xA0` por
  `0xD6` não é comprovadamente uma leitura inofensiva do estado local.
  Tampouco há evidência de que o buffer de transmissão exponha esse estado.
- Rastreando a inicialização original `0x080110a0` → `0x08017e34` →
  `0x08016ec0`, o buffer passado para transmissão I²C é `0x2000063c`, não o
  estado da interface `0x20000398`. A rotina de IRQ `0x08016fd4` envia bytes
  a partir desse buffer; uma busca do endereço literal na imagem original
  encontrou sua referência na inicialização. Isso não exclui acesso indireto
  ou por outros endereços, nem demonstra que contenha volume ou saída.
  A leitura de EEPROM descrita no datasheet envolve *dummy write*, de modo
  que o teste de leitura do GD32 continua exigindo caracterização da operação.
- Investigação adicional do driver: os valores de flags usados por
  `0x08016fd4` correspondem a endereço reconhecido, buffer recebido (RBNE),
  buffer de transmissão vazio (TBE), STOP e erro de ACK (AERR). No modelo
  Unicorn em `test_gd32_i2c_repeated_start.py`, uma sequência **assumida**
  de escrita com dois bytes, repeated START, leitura e NACK enviou os bytes do
  buffer de transmissão, mas deixou o contador de recepção com os dois bytes
  pendentes; uma escrita posterior com STOP os incluiu antes do novo comando.
  Um STOP normal zerou o contador. Os dois testes passaram, porém as flags
  foram injetadas manualmente, callbacks estavam desabilitados e o periférico
  I²C/SA9312L não foi emulado: não sabemos se a sequência real é essa.
  Isso é motivo para não simplesmente trocar `0xA0` por `0xD6` na leitura de
  EEPROM e tratar a operação como inofensiva.
- Novos cenários com o mesmo modelo: uma leitura direta simulada
  (endereço reconhecido e TBE, sem escrita anterior) não entrou no modo de
  transmissão; o contador de endereços ficou em 1. Já quatro leituras
  simuladas com dois bytes de escrita cada deixaram oito bytes pendentes:
  depois, o comando `20 D0` ficou além dos nove bytes que `0x08017c68` copia.
  Um quinto teste apagou o contador manualmente antes do segundo endereço e
  manteve o comando seguinte intacto no modelo. Isso é uma hipótese de
  mitigação, não um patch: falta identificar com segurança uma leitura e
  definir o momento certo no periférico. Os cinco testes desse arquivo
  passaram, mas dependem das flags e ordem
  fornecidas pelo teste: não demonstram que o aparelho realmente apresente
  essas sequências. Se ocorrerem, usar leituras repetidas sem corrigir o
  contador pode fazer mensagens seguintes serem perdidas.
- **Protótipo offline de leitura:** `m79-readback-prototype.s` envolve a
  chamada ao driver I²C em `0x0800D894`. Se, após o tratamento original, o
  driver estiver no segundo endereço, em transmissão, sem byte transmitido,
  e houver exatamente dois bytes recebidos `C3 3C`, ele descarta apenas
  esses bytes e prepara um snapshot de oito bytes no buffer TX existente:
  `4B 31 01 flags_saida volume_PO volume_LO entrada XOR`. O XOR cobre os
  sete bytes anteriores. A hipótese é pedir a leitura pelo HID selector
  `12`, operação `E4`, alvo `D6`, endereço `C3 3C` e oito bytes; não se sabe
  se a ponte gerará no aparelho a sequência de flags usada pelo teste.
  O ponto de intervenção fica em uma interrupção, então tempo, concorrência,
  clock stretching e falhas podem afetar a comunicação normal.
- `test_m79_readback_prototype.py` executou 11 cenários de leitura/driver e
  14 de regressão de controles com flags I²C injetadas; todos passaram.
  O modelo inclui casos de byte final e segundo endereço na mesma IRQ,
  leituras repetidas, mudança do estado e escrita normal posterior. Os
  callbacks externos e o hardware SA9312L não são emulados. O decodificador
  experimental `k11_readback_model.py` passou em três testes com relatórios
  sintéticos, incluindo sequência, assinatura, versão, limites e XOR.
- Candidato posteriormente autorizado e enviado:
  `M79-READBACK-PROTOTYPE-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `4b6af19d06bff8beaa988c1f355477fe9318e1429866f43aac5a9dd8704b1965`,
  binário `df3a70db7585645791ea5582cbc860c45d48e31bc5e56009112c86d86235d973`,
  193.684 bytes em `0x08008000`–`0x08037493`, 95 páginas. Round-trip Intel
  HEX, 86 testes anteriores e os 25 testes do protótipo passaram offline.
  `sa9312-readback-probe.swift` foi somente verificado pelo compilador; faz
  no máximo uma leitura tentativa e não confirma a imagem instalada.
  A leitura física continua não comprovada. Após autorização, o bootloader
  `28e9:028b` confirmou base `0x08008000`; os hashes, faixa e 95 páginas
  foram conferidos. O apagamento retornou ACK `02 01` e o envio dos 193.684
  bytes retornou ACK `02 02`, sem leitura de volta. Reinício e teste pendentes.
- Após o usuário informar reinício, o controle EEPROM retornou resposta
  válida `WTC`/sequência `71`. A única tentativa de leitura do GD32
  `01 72 12 E4 D6 C3 3C 08 00 00 00 00 00 00 00 00` expirou após três
  segundos sem relatório correspondente. Não houve retry. O K11 continuou
  enumerado e ativo no IORegistry após o timeout; isso não estabelece que o
  barramento I²C ou a interface do GD32 estejam funcionais. Se houve alguma
  transação, o que ocorreu no barramento e os conteúdos lidos são desconhecidos.
  O usuário informou em seguida que o aparelho estava **travado** e confirmou
  que voltou a funcionar após desligar e religar. Não repetir a leitura sem
  entender a causa e planejar um teste seguro.
- **Investigação offline do travamento:** em `0x08016FD4`, o driver original
  só passa do modo ocioso (`2`) para transmissor (`0`) ao observar o segundo
  endereço (`contador == 2`) e `TBE`. Se começar uma leitura enquanto o
  modo está `2`, com apenas um endereço reconhecido, o código não alimenta
  o registrador de dados. No modelo do firmware instalado, 100 interrupções
  TBE simuladas nessa condição não produziram byte nem progresso. Um STOP
  entre a escrita do endereço e a leitura também deixou esse mesmo estado
  no modelo. Um TBE que chega *depois* do segundo endereço, por sua vez,
  funcionou no cenário simulado de repeated START.
- Isso identifica **um mecanismo possível**, não a causa comprovada:
  não observamos se a operação `E4` fez leitura direta, repeated START ou
  STOP intermediário, nem o estado inicial real do driver. Em outro teste
  simulado, iniciando em modo transmissor (`0`), uma leitura direta
  transmitiu bytes antigos do buffer, em vez de travar; logo, o resultado
  depende também do estado prévio. O GD32 pode manter SCL baixo aguardando
  dados e/ou permanecer em interrupções, mas não medimos clock stretching nem
  as prioridades durante o travamento. As funções de consulta/limpeza de
  flags e a chegada das interrupções foram substituídas por stubs nos
  testes; a montagem real de `0x080174D8` foi conferida e lê STAT0/STAT1 ao
  limpar ADDSEND, algo que o pseudocódigo omite.
- `test_m79_readback_prototype.py` agora cobre 15 cenários de driver,
  inclusive as alternativas acima; passaram offline. Não houve nova leitura
  no aparelho. Antes de outro teste físico, é necessário um plano de
  diagnóstico com controle de tempo/recuperação e uma nova imagem
  especificamente autorizada, caso se decida modificar a interrupção.
- **Continuação offline:** `test_gd32_i2c_mmio.py` executa também os helpers
  reais de leitura/limpeza de flags, em vez de substituí-los por stubs. Com
  registradores e interrupções ainda fornecidos manualmente, três cenários
  passaram: leitura direta sem progresso, STOP intermediário sem progresso e
  repeated START com snapshot. Não há emulação de side effects dos
  registradores, geração automática de interrupções, timing ou linhas I²C.
- O experimento separado `m79-readback-direction-experiment.s` intercepta
  a limpeza de ADDSEND em `0x08016FF8`, reproduz as leituras STAT0/STAT1 e
  examina o bit TRS de direção. Quando o cenário simulado é uma leitura
  direta, ele prepara o snapshot antes de o driver transmitir, em vez de
  aguardar um segundo endereçamento. `test_gd32_i2c_direction_experiment.py`
  passou em nove testes offline, incluindo leitura direta, TBE atrasado,
  ponteiro ausente, escrita normal, STOP seguido de leitura, repeated START
  e duas leituras com estado diferente. Com os três testes de MMIO
  anteriores, são doze cenários.
  Os valores de registradores continuam injetados: isso não reproduz o
  funcionamento físico nem identifica o que causou o travamento.
- Essa hipótese, nessa etapa, **não estava pronta para o aparelho**: modifica um
  caminho de interrupção compartilhado, altera seu tempo e responderia com
  estado a qualquer leitura direta correspondente, não apenas ao pedido
  experimental. Não há watchdog/recuperação comprovados nem conhecimento da
  sequência real do SA9312L. Não foi enviado nenhum novo comando ao dispositivo.
- **Candidato posterior com salvaguarda experimental:**
  `M79-READBACK-DIRECTION-GUARD-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `d1dccb7172f099e4d0aa2e6b2e78d416f32ecc638efd82f8c7af63013ca063b8`,
  binário `9195d6a89a57cf2f3164d55dff0fdb6b7cd8e1483ccdf04c8e531c44e4744ba9`,
  193.884 bytes em `0x08008000`–`0x0803755B`, 95 páginas. Inclui o
  experimento TRS e, na hipótese específica de 16 interrupções de buffer
  sem progresso com direção de transmissão, desativa BUFIE e registra o
  fato em RAM. Isso **não garante recuperação nem impede todo travamento**:
  pode deixar I²C indisponível até reinício, não trata bloqueio sem
  interrupções e depende do comportamento real do periférico.
- A geração dessa imagem fez round-trip Intel HEX e passou 86 testes
  existentes e 30 testes de guarda, direção, controles e decodificador;
  registradores e interrupções ainda são simulados.
  Posteriormente o usuário autorizou a imagem e uma leitura: o bootloader
  `28e9:028b` confirmou base `0x08008000`, os hashes e 95 páginas foram
  conferidos, e o apagamento e envio retornaram `02 01`/`02 02`. Sem leitura
  de volta. Após reinício informado, a leitura única autorizada retornou
  sequência `72`, tamanho `08` e quadro
  `4B 31 01 1C 63 63 02 65`, assinatura e XOR válidos. A interpretação
  proposta é PO ativo, PO 99, LO SE 99 e entrada 2. O usuário relatou que
  o visor mostra literalmente `E 23` e que o aparelho estava **travado**.
  A resposta não comprova leitura confiável nem sucesso da salvaguarda.
- Depois, o usuário esclareceu que o volume estava mesmo em **99** e informou
  que o aparelho voltou após religar. Assim, o valor 99 do quadro é
  consistente com o volume observado naquele momento; ainda faltam testar
  alterações de volume e saída. O travamento pós-leitura permanece real e
  sem causa estabelecida; não inferir que a salvaguarda funcionou.
- **Identificação de `E 23`:** o vetor IRQ 34 aponta para `0x0800D804`, o
  handler `I2C1_ER_IRQHandler`. Ele desabilita interrupções do I²C1 e o
  periférico, chama o tratamento fatal com prefixo `E ` e o nome
  `I2C1_ER_IRQHandler`; a rotina `0x0800E31C` mapeia esse nome para `23`,
  exibe `E 23` e entra no caminho fatal. O teste
  `test_gd32_i2c_error_irq.py` executa o vetor e o formatador reais em Unicorn
  e confirmou os efeitos com flags injetadas; não observou a flag real do
  aparelho. Isso explica o código e por que o tratamento original trava,
  mas não prova qual das flags I²C causou a interrupção física.
- Uma hipótese forte é `AERR` no término da transmissão: o
  [manual GD32F30x, seção 18.3.7](https://www.gd32mcu.com/data/documents/userManual/GD32F30x_User_Manual_Rev3.0.pdf)
  descreve que o NACK normal do master no último byte de uma leitura gera
  essa flag no slave. A implementação original também procura `AERR` no
  handler de eventos, mas o vetor separado de erro leva à rotina fatal.
  O teste anterior injetava `AERR` diretamente no handler de eventos e não
  modelava a interrupção de erro separada — uma lacuna importante.
  `AERR` é hipótese, não medição; outras flags de erro continuam possíveis.
- **Candidato offline de tratamento seletivo:**
  `M79-READBACK-NACK-OFFLINE-UNVERIFIED.hex`, SHA-256 HEX
  `b783f01a81223b06b68b311464f512a0c479dbcdab39aadf43652d8f4f0a045a`,
  binário `94bb417c1ede2eaafa7cd70158cca8c5fe07ac5e436f09b35cebbb02e7ab0f9a`,
  194.096 bytes em `0x08008000`–`0x0803762F`, 95 páginas. Desvia somente
  o vetor `I2C1_ER`; o handler original permanece intacto. A inicialização
  em `0x08019012`–`0x08019018` configura VTOR para `0x08008000`, onde fica
  o vetor alterado. Para `AERR` isolado em transmissão de snapshot marcada
  e com contagem limitada de bytes, limpa a flag e restaura os contadores;
  mantém o tratamento fatal original para outras flags ou estados inesperados.
  Há tratamento específico para um STOP simultâneo ou posterior e uma IRQ
  de erro vazia pendente. Não sabemos se a flag física era de fato AERR.
- Passaram offline os 86 testes existentes e 40 testes de vetor original,
  NACK, STOP, outras falhas, controles, direção e decodificador. A simulação
  injeta registradores e só modela parcialmente `write-zero-to-clear`; não
  modela arbitração NVIC, temporização, linhas I²C ou hardware USB. A imagem
  foi gerada e passou round-trip Intel HEX. Após autorização, o bootloader
  `28e9:028b` confirmou base `0x08008000`; hashes e 95 páginas conferidos,
  apagamento ACK `02 01` e envio de 194.096 bytes ACK `02 02`. Sem leitura
  de volta. Após o reinício informado, uma tentativa retornou
  `4B 31 01 1C 63 63 02 65` com sequência e checksum válidos: interpretação
  PO ativo, PO 99, LO SE 99, entrada 2. O usuário informou que o knob
  continuava respondendo. A pedido dele, uma segunda leitura retornou
  `4B 31 01 1C 21 63 02 27`, interpretada como PO ativo, PO 33, LO SE 99,
  entrada 2. Em seguida, a pedido do usuário, uma terceira leitura com
  apresentação somente da saída ativa retornou LO SE, volume 65. A opção
  `--active-only` apenas filtra a apresentação no Mac: o protocolo ainda
  transporta os dois volumes. O usuário confirmou em seguida que estava
  funcionando e pediu nova leitura, que retornou LO SE, volume 40.
  `sa9312-readback-probe.swift` aceita explicitamente apenas
  `--installed-readback-nack-candidate` para evitar repetir por engano o
  experimento que travou; a ferramenta não detecta a imagem de fato.
- **Exercício físico autorizado:** leitura inicial LO SE 40; passos
  `40 → 41 → 40`; toggle para PO 33; passos `33 → 34 → 33`; novo toggle
  para LO SE 40. Seleção explícita de PO duas vezes permaneceu em PO 33;
  seleção explícita de LO SE retornou a LO SE 40. Em seguida,
  `exercise_k11_controls.py --run-3-cycles` executou três ciclos de
  seleção explícita de PO, passo acima/abaixo, seleção explícita de LO SE,
  passo acima/abaixo, com leitura após cada ação. Nas três iterações os
  resultados foram PO `33 → 34 → 33` e LO SE `40 → 41 → 40`; terminou em
  LO SE 40. No total desses exercícios, 29 leituras de estado e 27 comandos
  foram concluídos sem timeout nem retry. Isso verifica consistência entre
  comandos e estado reportado, não o efeito analógico ou mute; o visor não
  foi observado independentemente em cada passo.
- O volume UAC observado no Mac não acompanhou diretamente o knob: níveis
  locais 18, 25 e 99 mantiveram −36 dB/18,4%; em 0 foi observado
  −37 dB/17%, por motivo ainda desconhecido.

## Alterações no firmware e variantes

Todas as variantes são construídas a partir do M79 original, verificando o
SHA-256 do binário e os bytes esperados antes de aplicar cada modificação.
Os hooks são adicionados a partir de `0x08037190`, dentro da última página
de 2 KiB já ocupada pela aplicação original. Endereços abaixo são da aplicação
GD32, não do firmware USB SA9312L.

### Slider do macOS: investigação da ponte USB

Os descritores USB estão na imagem 8051 obtida da EEPROM SA9312L, não na
aplicação GD32. No arquivo de análise `sa9312-k11-code-offset5.bin`, o
handler de descritores em `0x20AD` aponta para as configurações `0x116C`
(UAC2) e `0x142E` (UAC1). Os offsets são nessa imagem sem o invólucro de
cinco bytes, não offsets da EEPROM bruta.

- A Feature Unit UAC2 em `0x11CD`, ID `0x0A`, anuncia controles
  master/L/R `0x03 / 0x0C / 0x0C`: mute no master e volume gravável nos
  canais L/R. A UAC1 em `0x1477` anuncia `0x01 / 0x02 / 0x02`, também
  com mute master e volume L/R. `inspect_sa9312_audio_descriptors.py`
  reproduz a inspeção offline; três testes passaram, incluindo imagem
  alterada e descritor inválido.
- Remover os anúncios de volume desses descritores é uma hipótese para o
  macOS deixar de apresentar o controle de hardware. Não se sabe se o macOS
  criaria um controle virtual nem se o USB reenumeraria e tocaria corretamente
  depois da mudança.
- A imagem SA9312L precisaria ser alterada na EEPROM para mudar esses
  descritores; **isso não é uma gravação GD32**. Não há capacidade física da
  EEPROM estabelecida, restauração comprovada nem recuperação independente.
  As duas leituras idênticas de 32 KiB não provam backup integral. Não foi
  escrita EEPROM nem gerada imagem SA9312L modificada.

### Candidato GD32: somente HID e volume exato

`M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex` é uma alteração separada
no GD32. Mantém USB Audio para reprodução, seleção de saída, toggle,
passos e leitura, mas faz o processamento dos pedidos UAC de volume apenas
guardar o estado original, sem gerar evento de volume local. Na entrada USB
em PO/LO SE, a atenuação UAC continua neutralizada no cálculo de ganho.
O controle de mute permanece no caminho original e não foi validado.

O novo quadro `7F NN` usa `NN` diretamente como nível decimal de 0 a 99,
com evento associado à saída ativa no momento do recebimento. Valores acima
de 99 não são níveis; `A1`–`A5` continuam comandos separados. A fila descarta
o evento se a saída mudar antes da aplicação. Assim como no hook absoluto
anterior, o evento é descartado em menu/tela incompatível ou se a entrada
selecionada não for USB. A mudança **não remove** o slider do macOS: o
descritor da ponte não foi alterado.

- HEX SHA-256 `35f591429a9a06cde6d45ead2fe1cdea23c8b46d623d6bc006a83bf261921666`;
  binário SHA-256 `c4d9e854e020f9651e701d33e510de603f3e04c150ecdd5203f8aa71f4cdc0dd`.
- 194.140 bytes, `0x08008000`–`0x0803765B`, 95 páginas; round-trip Intel
  HEX confirmado. Após autorização, o bootloader `28e9:028b` confirmou base
  `0x08008000`, hashes e páginas foram conferidos, e o apagamento e o envio
  retornaram ACK `02 01` e `02 02`. Sem leitura independente da flash;
  reinício e teste físico pendentes.
- Passaram 86 testes existentes e 50 testes da variante, incluindo 100 níveis
  em cada saída e nos dois parsers, todos os valores atravessando o callback
  I²C em emulação, 121 valores UAC sem evento local, ganho UAC neutralizado,
  seleção, passos e regressões de leitura/NACK. Não reproduzem USB, áudio
  analógico, agendamento real ou uso simultâneo do dispositivo.
- O helper tem a opção `--installed-exact-volume-candidate set 0..99`,
  ainda **não testada no aparelho**; ele não consegue validar qual imagem
  está de fato instalada. Toda gravação adicional exige autorização explícita
  para a imagem específica.

### Implementação atual: saída e volume

O transporte é o HID normal `2972:0099`, Output report ID `1`, 16 bytes
incluindo o ID. O selector `0x11` no SA9312L configura uma operação I²C;
nesse uso, `0x98` é o formato observado de escrita e `0xD6` o endereço
deslocado do GD32 (`0x6B` de 7 bits). A confirmação HID indica apenas que a
ponte respondeu, não que a interface executou o pedido.

**Selecionar uma saída:**

| Destino | Relatório, com sequência `0x72` |
| --- | --- |
| PO | `01 72 11 98 D6 7F 00 01 A1 00 00 00 00 00 00 00` |
| LO SE | `01 72 11 98 D6 7F 00 01 A2 00 00 00 00 00 00 00` |

O SA9312L encaminha respectivamente `7F A1` e `7F A2`. Os dois novos hooks
do parser GD32 exigem uma mensagem completa de exatamente dois bytes e
colocam um evento específico na fila da interface. O handler seleciona o
destino solicitado, redesenha e reproduz as sinalizações usadas pelo duplo
clique. **Não é alternância:** pedir a saída já ativa não muda o estado, o que
torna repetição idempotente. O pedido é descartado com menu aberto, tela não
normal ou estado de saída inesperado; não há confirmação de execução pela
resposta HID. `sa9312-select-output.swift` implementa os dois pedidos e o
usuário confirmou ambos no visor, PO → LO SE → PO.

**Volume:** o mesmo formato de escrita, com bytes I²C `20 VV`, alimenta o
parser de volume existente. `VV` é o valor UAC assinado em complemento de
dois; por exemplo, `D0` representa −48 dB e gerou nível local 6 em PO no
teste. Os quatro hooks `on_pc_volume` convertem a atenuação `a` para
`round(99 × ((63 − min(a,63))/63)²)` e colocam na fila um evento que codifica
saída de origem e nível absoluto. A tarefa de interface descarta o evento se
a saída mudar antes de consumi-lo e altera apenas o volume daquela saída;
o trecho de ganho evita dupla atenuação USB nas saídas previstas. O knob
continua independente. A alteração do nível local foi confirmada no visor;
o efeito analógico e mute não foram verificados. São 64 valores UAC
distintos, não 100 níveis acessíveis por esse caminho absoluto.

| Endereço(s) | Modificação | Variantes |
| --- | --- | --- |
| `0x0800A050`, `0x0800AED6`, `0x0800AF12` | Substitui as transições de duplo clique e dos dois sentidos do menu OUT para pular LO fixo. | Combinada, diagnósticos e absoluta. O usuário confirmou somente o duplo clique na combinada. |
| `0x0800F8D0` | Hook que converte LO fixo salvo para LO SE ao carregar configuração, preservando a flag existente. | Combinada, diagnósticos e absoluta; cobertura offline, sem confirmação física da migração. |
| `0x0801319C`, `0x080131E0`, `0x08013364`, `0x080133AE` | Substitui instruções dos ramos que recebem volume esquerdo/direito por chamadas aos hooks. | Relativa, absoluta e rastreamentos; o diagnóstico I²C usa hooks de contagem próprios. |
| `0x08014520` | Intercepta a entrega do evento da fila ao handler de interface `0x08009DB0`. | Relativa, absoluta e seus rastreamentos. |
| `0x0801FB00` | Intercepta a carga dos parâmetros de atenuação do PC no cálculo de ganho, evitando dupla atenuação para as saídas cobertas pela variante. | Relativa: LO SE; absoluta: PO e LO SE. Mute permanece no caminho original, não validado de ponta a ponta. |
| `0x08017C78`, `0x080147EE`, `0x08036F00` | Instrumenta recepção ou exibição e reserva oito bytes inicializados em `0x2000B410`–`0x2000B417`. | Apenas diagnósticos; pontos usados variam por versão. O stack inicial continua em `0x2000B410` e cresce para baixo. |

`m79-lo-se-hooks.s` contém os hooks comuns e relativos;
`m79-absolute-hooks.s`, a lógica absoluta; `m79-i2c-diagnostic.s` e
`m79-volume-trace.s`, a instrumentação. `test_m79_lo_se.py` monta essas
variantes conforme a opção escolhida; não se deve editar os HEX originais.

| Imagem | Faixa final | SHA-256 do HEX | Situação |
| --- | --- | --- | --- |
| `M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex` | `0x0803725F` | `fd05fc6af281cdf5cd3c24f69f111050f1291d3236811e35663c1c09a5ea9983` | Gravada; usuário confirmou alternância PO/LO SE. |
| `M79-I2C-DIAGNOSTIC-OFFLINE-UNVERIFIED.hex` | `0x0803728F` | `9b8c641450fdbd7d1fea441a65c58864115ce96657761e7293746589dd5b1b5b` | Gravada; observou UAC no I²C. |
| `M79-VOLUME-TRACE-OFFLINE-UNVERIFIED.hex` | `0x0803733F` | `4c1c9c23feced6c517261c1ced5b75bcbf15f067005d04e7592710b8470a79b5` | Gravada; usuário confirmou mudança do visor em LO SE. |
| `M79-ABSOLUTE-PO-LO-OFFLINE-UNVERIFIED.hex` | `0x080372BB` | `4fa7cc0303ada12bd6171f026a20ef46b4d8201fe60c76d028c4d169613c8bbd` | Gravada e testada; LO SE funciona no visor, PO não. |
| `M79-ABSOLUTE-TRACE-PO-LO-OFFLINE-UNVERIFIED.hex` | `0x080373A3` | `af59f893afaef77acbede4ecd2f8ab232551579226ad744f51a91e99308c2aa3` | Última enviada; reinício e teste pendentes. |

Todas começam em `0x08008000`, abrangem 95 páginas de 2 KiB e foram
verificadas por round-trip Intel HEX na geração. As cinco foram reproduzidas
byte a byte a partir dos fontes atuais durante a revisão da documentação.
A coluna de situação é o relato e os ACKs registrados, não uma leitura de volta.

### Protótipo relativo

`m79-lo-se-hooks.s` intercepta as quatro gravações de `0x20`/`0x21`, encaminha
mudanças do volume UAC à fila do knob em USB IN / LO SE e neutraliza a segunda
atenuação no cálculo de ganho desse modo. O consumidor distingue eventos
remotos de eventos físicos e descarta os remotos quando um menu está aberto ou
a entrada ou saída mudou. A lógica de mute continua no código original.

`test_m79_lo_se.py` monta o código com LLVM e testa as instruções em Unicorn.
Com LLVM instalado pelo Homebrew e `unicorn` instalado num ambiente Python,
execute `python test_m79_lo_se.py -v`. Os testes verificam a identidade do
binário, os bytes substituídos e o caminho do evento até o trecho original
que muda o volume local de `60` para `59` e pede atualização do visor. A fila e
a atualização física do visor são simuladas. Com `--emit-candidate <novo.hex>`,
o script exporta um Intel HEX após os testes e confirma com `llvm-objcopy` que
reler o arquivo recupera os mesmos bytes.

`M79-LO-SE-OFFLINE-UNVERIFIED.hex` é o candidato experimental mais antigo,
que não foi gravado. Os hooks ocupam `0x08037190`–`0x0803724B`, dentro da última
página de 2 KiB já ocupada pelo M79 (`0x08037000`–`0x080377FF`), sem exigir
uma página adicional. Não houve leitura do conteúdo desse trecho no aparelho.

A variante de volume sem PO/LO SE exclusivo não foi gravada.

## Variante PO / LO SE sem LO fixo

`M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex` acrescenta ao patch de volume três
mudanças de transição: duplo clique (`0x0800A050`) e os dois sentidos do menu
OUT (`0x0800AED6`, `0x0800AF12`). O
[projeto fire1ce](https://github.com/fire1ce/fiio-k11-r2r-double-press-skips-fixed-line-output)
serve de referência para a primeira mudança e deixa LO no menu. A variante
também converte LO fixo salvo para LO SE ao carregar a configuração
(`0x0800F8D0`). Os testes executam offline os três caminhos do firmware e
verificam a conversão do estado salvo. Veja abaixo a gravação e o teste no aparelho.

## Protocolo observado no atualizador oficial Windows

Análise estática de `GD32_MCU_HID_IAP_Programmer.exe`, PE x86 do ZIP M79,
SHA-256 `a6d8a4c9478a7c7260f3f668266e75e720c26af51e7dfa434ef288d4c433e5cc`.
O fluxo em `0x00403F90` obtém o tamanho e o endereço do HEX, calcula os
setores abrangidos e segue a sequência abaixo. As funções de transporte
`0x0042E740` e `0x0042E790` chamam `WriteFile` e `ReadFile`.

| Etapa normal | Evidência no executável |
| --- | --- |
| Consultar endereço mínimo da aplicação | `0x0042EAB0`: envia Output ID `1`, comando `05`, restante zerado. Lê Input ID `2`, seguido de endereço de quatro bytes little-endian. Aborta se a imagem começa antes dele. |
| Preparar e apagar | `0x0042EC60`: Output ID `1`, comando `02`, endereço LE32, **contagem de setores em um byte**, tamanho LE32, padding zero. Espera `02 01`. |
| Enviar a imagem | O slot `+4` das tabelas em `0x005DDA1C`, `0x005DDA54` e `0x005DDA8C` aponta a `0x004164D0`. `0x0042EE20` envia relatórios `01 03` seguidos de dados, sem endereço por bloco. A carga é o tamanho do relatório OUT menos dois (62 bytes com o descritor observado). O executável envia o bloco de resto com padding zero. |
| Checar conclusão | `0x0042EF00`: espera `02 02`. Esse caminho verifica o status; não faz leitura de volta da imagem nem comparação de hash. |

O [exemplo USBD publicado pela GigaDevice](https://github.com/GigaDevice-GD32-MCU/GD32F30x_Firmware_Library/blob/main/Firmware/GD32F30x_usbd_library/class/device/iap/Source/usb_iap_core.c)
usa o mesmo VID/PID e a consulta `05` somente leitura, mas **não é a
implementação do FiiO**: no exemplo, `03` leva endereço por bloco e `02` põe
o comprimento em outro offset. Para os pacotes normais, a referência é o
executável que veio no ZIP M79. A sequência levantada estaticamente foi
confirmada no aparelho pelos status registrados abaixo, sem verificação
independente da flash ou teste de recuperação pelo Mac.

**Consulta validada no aparelho:** em modo `UPDATE` (`28e9:028b`), o IOHID
do macOS enviou somente `01 05` com padding zero (64 bytes) e recebeu
`02 00 80 00 08` com padding zero (17 bytes). O endereço retornado,
`0x08008000`, coincide com a base do M79 original e do HEX experimental.
Não foram enviados comandos de apagamento, gravação ou saída do bootloader.

**Primeira gravação pelo Mac:** após autorização explícita, `28e9:028b`
confirmou novamente `0x08008000`, respondeu `02 01` ao apagamento das 95
páginas e `02 02` após o envio de 193.120 bytes do
`M79-LO-SE-PO-ONLY-OFFLINE-UNVERIFIED.hex`
(SHA-256 do HEX `fd05fc6af281cdf5cd3c24f69f111050f1291d3236811e35663c1c09a5ea9983`).
Ao concluir a gravação, o aparelho permaneceu em `UPDATE` até o reinício
manual pelo usuário. O status não verifica os bytes gravados por leitura
independente.

**Teste depois do reinício:** o usuário confirmou que o seletor alterna
apenas entre PO e LO SE. Em modo normal, o Mac confirmou que o mesmo
descritor HID do SA9312L continua exposto. Um passo UAC reduziu os valores
dos dois canais de 0 dB para −2 dB, mas o usuário confirmou que o número no
visor não baixou. A parte de volume do patch, portanto, não funcionou nesse
teste. À época não sabíamos se o GD32 recebia a mensagem; testes diagnósticos
posteriores confirmaram a recepção UAC.

## Diagnóstico I²C no visor

`M79-I2C-DIAGNOSTIC-OFFLINE-UNVERIFIED.hex` mantém a seleção PO ↔ LO SE e usa
o comportamento original de volume UAC. O código em `m79-i2c-diagnostic.s`
instrumenta a recepção I²C antes da fila e as quatro entradas dos ramos
`0x20`/`0x21`. O visor mostra `RRVHHHH`: `RR` é o contador decimal de
mensagens com dados (módulo 100), `V` é o contador de entradas no ramo
de volume (módulo 10), e `HHHH` são os primeiros dois bytes da mensagem
mais recente em hexadecimal (segundo byte `00` se ausente). O visor pode
não mostrar uma mensagem intermediária se outra chegar antes da atualização.

- Gerar: `python test_m79_lo_se.py -v --emit-diagnostic <novo.hex>`.
- Validado offline: 17 testes, round-trip Intel HEX e reprodução byte a byte.
  A imagem ocupa `0x08008000`–`0x0803728F` (193.168 bytes, nas mesmas 95 páginas).
  SHA-256: `9b8c641450fdbd7d1fea441a65c58864115ce96657761e7293746589dd5b1b5b`.
  Naquele momento, LCD físico e comunicação USB/I²C ainda não haviam sido testados.
- Plano então definido: confirmar primeiro que `RR` muda
  com uma troca de taxa de amostragem durante uso da entrada USB. Depois,
  com o visor estável, compare antes e depois de um passo UAC e do HID Output
  ID `1` com `20 FF`, separadamente. Uma alteração reproduzível de `RR` sem
  alteração de `V` aponta para recepção sem entrada no ramo de volume. Sem
  reação de `RR`, com controle positivo válido, não houve recepção detectada
  para aquele estímulo nas condições testadas.

## Ferramenta de gravação encontrada

O usuário indicou [kflasher](https://github.com/ishmaildev/kflasher); o código
foi clonado em `kflasher/`, commit `fd8c5a33b8491a754a33557e35b5baec85fc3e33`.
O projeto documenta e implementa o protocolo IAP para o K11 R2R via WebHID.
Sua documentação relata uma captura USB do atualizador oficial, mas isso é
evidência do projeto, não uma captura que verificamos. A interface chama o
status `02 02` de verificação, embora não leia a flash de volta; também só
instala a espera pelo status final depois de enviar o último bloco, podendo
perder uma resposta antecipada. Não foi usado para gravar esta imagem.

O script usado na primeira gravação não foi preservado no projeto. Buscas no
histórico local não o recuperaram; não confundir a documentação do protocolo
com uma cópia executável daquela ferramenta.

### Gravador local deste projeto

`fiio-flasher.html` e `fiio-flasher.js` são uma implementação WebHID própria,
baseada no protocolo do atualizador oficial e no kflasher. Na raiz do projeto,
`python3 -m http.server 8765 --bind 127.0.0.1` disponibiliza a interface em
`http://127.0.0.1:8765/fiio-flasher.html` para Chrome ou Edge. O usuário deve
selecionar o dispositivo e o HEX no navegador; a ferramenta aceita apenas o
hash do diagnóstico citado acima. O status final não faz leitura de volta.
`node test_fiio_flasher.js` valida offline hash, parsing, vetores e quadros.
A página foi aberta no navegador e WebHID apareceu disponível, mas a
implementação não foi testada com o aparelho nem usada para gravar.

### Gravação nativa do diagnóstico

Por solicitação do usuário, `fiio-iap.swift` implementa o transporte IOHID
nativo; compila com `swiftc fiio-iap.swift -o fiio-iap`. A consulta `--query`
confirmou `28e9:028b`, relatórios 64/17 e endereço mínimo `0x08008000`. Após
autorização, `--flash` enviou a imagem binária de 193.168 bytes (SHA-256
`4bd84536b839343b423e6ad5000a0dfeb733b6a1b734608a3d47502c05686484`):
o bootloader respondeu `02 01` ao apagamento das 95 páginas e `02 02` após
o envio. Não houve leitura independente da flash. O teste no visor é descrito
abaixo.

**Teste no aparelho:** após reiniciar, o usuário leu `08421FE`. Ao mudar a
taxa de amostragem, leu `11621FE`: a recepção avançou de 08 para 11 e o
contador de volume de 4 para 6, controle positivo para a instrumentação.
Em seguida, o Mac enviou uma vez ao HID normal `2972:0099` o Output ID `1`,
payload `20 FF` com padding; IOHID retornou sucesso e o usuário confirmou que
o visor permaneceu `11621FE`. Isso indica ausência de recepção detectada para
esse estímulo específico, não ausência de todos os possíveis comandos HID.
Inicialmente, o usuário relatou que mudar o volume não alterava o código;
o teste posterior abaixo observou uma mudança.

**Passo UAC isolado:** no máximo, o usuário observou `1802100`; ao reduzir um
passo observou `23221FE`. Assim, o contador I²C passou de 18 para 23 e o de
entradas em volume de 0 para 2 (módulo 10); o último par foi `21 FE`. Isso
mostra que mensagens de volume chegam ao parser nesse teste, mas não explica,
por si só, por que o patch anterior não mudou o volume local.

**Investigação offline do patch anterior:** `test_m79_lo_se.py` agora executa
o handler original completo de knob (com relógio e desenho simulados) após o
despacho remoto. Na tela de volume (`0x20000409 = 1`), o evento `0x8C`
reduz o nível de 60 para 59; na tela `2`, a redução ocorre na chamada seguinte.
Isso não reproduz o fluxo I²C, a fila real nem o agendamento do aparelho.

Foram reproduzidas duas limitações independentes: uma variação de 2 dB gera
apenas um evento do knob, pois o hook usa somente a direção; e o despachante
descarta eventos remotos na tela de entrada (`0x20000409 = 0`), embora o
firmware original aceite ali um evento físico para mudar à tela de volume.
Não há evidência de que a tela de entrada estivesse ativa no teste que falhou;
o usuário relatou que o visor permanecia no volume. A causa daquela falha
permanecia indeterminada naquele momento; o rastreamento abaixo confirmou o
encaminhamento em LO SE. Os 21 testes então existentes passaram offline.

### Diagnóstico do patch de volume

`M79-VOLUME-TRACE-OFFLINE-UNVERIFIED.hex` combina o patch anterior de volume e
PO/LO SE com instrumentação do hook e do despachante. O visor mostra `HQDRIOS`: chamadas do hook,
envios bem-sucedidos à fila, eventos remotos consumidos (cada contador módulo
10), resultado do último despacho (`1` menu, `2` tela, `3` entrada, `4`
saída, `5` encaminhado), entrada, saída e tela observadas no despacho.
Contadores são independentes e podem mudar em momentos diferentes; o resultado
e os estados são do último evento remoto consumido, não necessariamente do
último hook. O visor físico e o agendamento não são emulados.

O candidato ocupa `0x08008000`–`0x0803733F`, 193.344 bytes, 95 páginas;
SHA-256 do HEX `4c1c9c23feced6c517261c1ced5b75bcbf15f067005d04e7592710b8470a79b5`.
Gerar em arquivo novo com `--emit-volume-trace`. Quarenta testes offline
passam, incluindo cenários repetidos com e sem instrumentação, validação de
descarte e formatação do visor; o gerador confere o round-trip Intel HEX.
**Segurança de áudio:** como no patch anterior, esta variante remove a
atenuação UAC em LO SE; a saída pode ficar mais alta do que o volume do Mac
sugere. Desconecte amplificador/fones ou mantenha equipamento externo mutado
durante o teste. Nova gravação exige autorização explícita.

**Gravação autorizada:** via `fiio-iap.swift`, o GD32 confirmou endereço
`0x08008000`, ACK `02 01` ao apagar 95 páginas e `02 02` após 193.344
bytes. SHA-256 do binário enviado:
`bbd89875a557a75a94d0fdbcbaf98b179ba361e0131c0ee22fbe7515a42aaca9`.
Não houve leitura independente da flash; o teste no visor é descrito abaixo.

**Resultado no aparelho:** inicialmente o usuário estava em PO; após um passo
no Mac o visor mostrou `8000000` (hook chamado, nenhum envio à fila).
Ao selecionar LO SE, registrou `0115222` ao aumentar e `2225222` ao baixar.
Na segunda leitura, o contador de envios e o de despachos passaram de 1 a 2;
resultado `5`, entrada `2`, saída `2`, tela `2`: o evento remoto foi
encaminhado ao handler. O contador de hooks é módulo 10 e pode ter dado a
volta. Isso confirma o caminho até o handler em LO SE, não comprova mudança
no nível local nem na saída analógica; o diagnóstico sobrepõe o visor normal.
O usuário posteriormente confirmou que, em LO SE, o nível no visor mudou ao
baixar e aumentar o volume pelo Mac.

### Modelo absoluto offline

Uma leitura CoreAudio posterior encontrou nos canais L/R do K11 a faixa
`−63..0 dB`, ambos em `0 dB` no momento da consulta. O modelo isolado
`absolute_volume_model.py` modela o mapeamento dos valores inteiros dessa
faixa para `0..99`; seus três testes passam. A mesma fórmula foi depois
implementada no candidato absoluto em Thumb.
Com esse mapeamento, `0 dB → 99` e `−2 dB → 96`, portanto a primeira mudança
poderia elevar bruscamente o LO SE se o nível atual for menor. O usuário
autorizou o salto que pode ocorrer na sincronização. O modelo não
estabelece que o nível zero seja silêncio nem sincroniza o Mac após movimento
físico do knob.

### Candidato absoluto PO / LO SE

O usuário pediu que o controle do Mac altere o volume local da saída ativa,
tanto PO como LO SE, preservando os dois valores separados. O candidato
`M79-ABSOLUTE-PO-LO-OFFLINE-UNVERIFIED.hex` faz o mapeamento `−63..0 dB →
0..99` para a saída ativa, mantendo a seleção exclusiva PO/LO SE. Um evento
pendente identifica a saída de origem e é descartado se a saída tiver mudado
antes do consumo. O volume de uma saída não é sobrescrito pelo comando dirigido
à outra; ao trocar de saída o valor salvo é mantido até chegar outra mensagem
de volume do Mac. O knob físico não atualiza o slider do Mac e uma mensagem
posterior do Mac pode substituir o valor ajustado pelo knob.

**Implementação do absoluto (`m79-absolute-hooks.s`):**

1. Nos quatro pontos do parser, se a entrada for USB (`UI_STATE + 6` igual a
   `1` ou `2`) e a saída for LO SE (`UI_STATE + 7 & 0x0F = 2`) ou PO (`= 4`),
   limita a atenuação ao intervalo `0..63` e calcula
   `floor(((63 − atenuação) × 99 + 31) / 63)`. O UAC expõe 64 valores inteiros
   nesse intervalo, portanto não alcança todos os 100 níveis individualmente.
2. Coloca na fila de interface um byte que codifica o nível e a saída de
   origem: `0x20..0x83` para LO SE, `0x84..0xE7` para PO. Os eventos físicos
   conhecidos, inclusive `0x0C`/`0x0D`, continuam passando ao handler original.
   Falha de envio ou fila ainda não inicializada não atualiza o estado UAC
   interno naquele hook; não há confirmação de retry posterior no aparelho.
3. Na tarefa de interface, revalida menu fechado, tela `1`/`2`, entrada USB e
   saída de origem. Escreve o nível em `UI_STATE + 3` para LO SE ou `+ 1`
   para PO e pede redesenho via `0x080150B8`; o loop original da interface
   deve perceber a mudança e atualizar o ganho. O evento é descartado se
   alguma condição falhar, inclusive se a saída tiver mudado. O teste em
   hardware confirmou a mudança no visor de LO SE, não a atualização em PO
   ou o ganho analógico.
4. Para evitar dupla atenuação, o hook em `0x0801FB00` zera os dois valores de
   atenuação do PC em USB/PO e USB/LO SE. Fora desses modos mantém o cálculo
   original. O estado UAC dos dois canais é espelhado pelo próprio parser;
   não há suporte demonstrado a equilíbrio independente L/R nessa abordagem.

**Risco:** remove a atenuação UAC nas duas saídas USB para evitar dupla
atenuação; um novo comando com o Mac no máximo pode colocar a saída ativa em
99. O valor 0 não foi demonstrado como silêncio; o mute continua pelo caminho
original, ainda não validado de ponta a ponta nesta variante. Fazer o teste
com amplificador/fones desconectados ou mutados e confirmar o comportamento
antes de ouvir.

Os 51 testes de emulação passam, com cenários repetidos para protótipos
anteriores, teste das 64 entradas inteiras e isolamento PO/LO. O HEX passa
round-trip com `llvm-objcopy`. Eles não simulam toda a cadeia USB, a fila real,
a atualização física do visor ou da saída analógica. A imagem ocupa a
faixa `0x08008000`–`0x080372BB`, 193.212 bytes, SHA-256
`4fa7cc0303ada12bd6171f026a20ef46b4d8201fe60c76d028c4d169613c8bbd`.
Gerar em arquivo novo com `--emit-absolute`.

**Gravação autorizada:** o GD32 confirmou a base `0x08008000`, retornou
`02 01` ao apagamento das 95 páginas e `02 02` após 193.212 bytes. SHA-256
do binário enviado:
`c60b4a49b77e7d0c5f8a3fbd4ee5c6a68364de9f4d27b0867916972ddd00ce87`.
Não houve leitura independente da flash; o teste inicial é descrito abaixo.

**Resultado inicial relatado:** o usuário confirmou que o controle absoluto
funciona no visor em LO SE, mas não em PO. O usuário esclareceu que em PO o
número no visor permanece igual. A causa e o efeito analógico não foram
isolados.

**Diagnóstico para PO:** `M79-ABSOLUTE-TRACE-PO-LO-OFFLINE-UNVERIFIED.hex`
instrumenta o candidato absoluto, sem alterar intencionalmente seu mapeamento.
O visor mostra `HQDRIOS`: contagens módulo 10 de chamadas ao hook, envios à
fila e eventos remotos recebidos; resultado do último despacho; entrada,
saída e tela. Resultado `1` = menu, `2` = tela, `3` = entrada, `4` = saída
diferente da do evento, `5` = nível alterado, `6` = nível já igual. As
contagens são independentes e podem mudar em momentos diferentes. Retomam-se
os riscos de áudio da variante absoluta; o diagnóstico ocupa o visor e não
comprova ganho analógico. Faixa `0x08008000`–`0x080373A3`, 193.444 bytes,
SHA-256 `af59f893afaef77acbede4ecd2f8ab232551579226ad744f51a91e99308c2aa3`.
São 65 testes offline, incluindo testes repetidos nas variantes instrumentada
e não instrumentada; fila, agendamento e visor reais não são emulados.
Após autorização, o GD32 confirmou base `0x08008000`, retornou `02 01` para
apagamento das 95 páginas e `02 02` depois de enviar 193.444 bytes; SHA-256 do
binário `57cd5813412b52b49cec0be6d434b028398c7ecd3ef574c6f72dfab4d178eda7`.
Não houve leitura de volta.

**Resultado informado pelo usuário em PO:** `62222C0` e, após diminuir um
passo no Mac, `82222C0`. O hook avançou de 6 para 8 e a contagem de envios à
fila permaneceu em 2. O estado do último evento consumido mostrava saída `C`
e tela `0`, com resultado `2` (tela descartada); esse estado é histórico, não
necessariamente uma leitura instantânea da saída. As leituras são consistentes
com duas condições excessivamente restritivas do patch anterior: testar a
saída pelo nibble inteiro como `4`, quando o handler original reconhece PO
pelos bits baixos `& 3 == 0`; e descartar a tela normal `0`.

**Correção preparada offline:** `M79-ABSOLUTE-PO-FIX-OFFLINE-UNVERIFIED.hex`
classifica PO pelos dois bits baixos, aceita a tela normal `0` e muda à tela de
volume ao aplicar um valor. Não altera as imagens anteriores: a opção
`--emit-absolute-po-fix` monta `FIX_PO` em `m79-absolute-hooks.s`. Foram
testadas as flags `0`, `4`, `8`, `C` e `1C`, o descarte após mudança de
saída e a preservação do outro volume. Os 80 testes passam (incluindo testes
repetidos das variantes); os HEX absoluto anterior, diagnóstico e correção
foram reproduzidos byte a byte. A cadeia física de áudio ainda não foi testada.
Faixa `0x08008000`–`0x080372C7`, 193.224 bytes, 95 páginas; SHA-256 do HEX
`c0cce893afb70fcc300400bf1a40fdbd9f37e47e699c4bfaf1c00dedb03c9063`.

**Gravação autorizada:** o GD32 confirmou base `0x08008000`, ACK `02 01` ao
apagar 95 páginas e ACK `02 02` após enviar 193.224 bytes. SHA-256 do binário:
`70ad5d9880255204d538c3297c4f4097dd3a4f68ee6314d9766f0d393ba21d64`.
Sem leitura independente. Nova gravação exige autorização explícita.

**Teste da correção PO:** o usuário confirmou que o volume passou a funcionar
em PO, mas que com o slider do Mac por volta de 50% o visor indicava 71. Na
consulta CoreAudio seguinte, os canais L/R estavam ambos em `−18 dB` e scalar
`0,5102041`; a fórmula atual mapeia `−18 dB → 71`. Portanto, nessa leitura,
o mapeamento do firmware corresponde ao dB recebido, mas a escala visual do
Mac não é linear em dB. A conversão `−32 dB → 49` é prevista pela fórmula,
mas não foi medida no aparelho nesse teste.

**Medições posteriores, somente leitura:** com o usuário ajustando o controle,
CoreAudio retornou L/R iguais em `−8 dB`, scalar `0,7621567`, e depois
`−31 dB`, scalar `0,25799954`. Junto com `−18 dB`, scalar `0,5102041`, os
três pontos coincidem, dentro do arredondamento informado, com
`scalar = ((63 + dB) / 63)²`. Isso é um ajuste aos pontos medidos neste Mac,
não demonstra que a curva seja igual em outros sistemas ou dispositivos.

**Candidato de curva Mac:** `M79-MAC-CURVE-PO-LO-OFFLINE-UNVERIFIED.hex`
combina a correção PO com `round(99 × ((63 − atenuação) / 63)²)`, para que o
número local acompanhe aproximadamente o scalar observado no Mac. Exemplos
modelados: −31 dB → 26, −18 dB → 51, −8 dB → 75. Há somente 64 valores de
entrada inteiros; não é possível alcançar todos os 100 níveis pelo Mac. Os 86
testes de firmware passaram (incluindo cenários repetidos) e os quatro testes do
modelo passaram; o HEX passou round-trip. Nada disso testa a cadeia real de
USB, áudio ou mute. Faixa `0x08008000`–`0x080372D3`, 193.236 bytes, 95
páginas; SHA-256
`aa46fbb61b01ad870f333d2d5e74f4d9095068cb7f11c7fe129fec1a1819ec62`.
Gerar arquivo novo com `--emit-macos-curve`; nova gravação requer autorização.

**Gravação autorizada:** o GD32 confirmou `0x08008000`, ACK `02 01` ao apagar
95 páginas e ACK `02 02` após receber 193.236 bytes; SHA-256 do binário
`99ea7a006ebd127be20467ca0765ceb8efb7228193b6dc3aaa29db8e3bf2a3ab`.
Sem leitura independente; reinício e teste no aparelho ainda pendentes.

## Leitura de volume local e troca remota de entrada

Investigação estática do M79 original (binário SHA-256 `9e572199...`), sem
envio de novos relatórios ao aparelho:

- O estado da interface fica em `0x20000398`: o handler do knob
  `0x08009DB0` usa o byte `+1` para o volume local de PO, `+3` para LO SE,
  `+6` para a entrada e `+7` para a saída/flags. O patch absoluto atual
  escreve os níveis locais correspondentes. Isso identifica estado na RAM do
  GD32; **não mostra um caminho USB para lê-lo**.
- O controle UAC que o Mac consegue consultar retorna o volume solicitado pelo
  host, não uma leitura confirmada do nível local. A fórmula da curva permite
  apenas estimar o nível depois de um comando efetivamente aplicado; não é
  confiável após girar o knob, trocar saída ou descartar evento.
- No código de seleção em `0x08009DB0`, o handler da interface altera `+6`
  nos ramos de confirmação do menu: USB usa `1`/`2`, coaxial `3` e óptica `4`,
  junto com flags e efeitos auxiliares. Esses valores internos **não são
  comandos USB**; simplesmente alterar o byte sem reproduzir as transições não
  foi validado.
- O driver I²C do GD32 em `0x08016FD4` contém tanto caminho de recepção quanto
  de transmissão; a inicialização vincula um buffer de transmissão e o
  callback de conclusão em `0x08017E24` é apenas `bx lr`. Isso não demonstra
  que o SA9312L leia o buffer, que ele encaminhe dados ao host, nem que exista
  um comando HID de leitura de estado ou seleção de entrada.
- No teste anterior, Output ID `1` / `20 FF` não gerou recepção I²C detectada
  com controle positivo, mas é apenas um relatório. Posteriormente, o firmware
  específico do SA9312L foi lido da EEPROM e revelou o despacho descrito acima;
  ainda não foi demonstrado um relatório seguro de leitura do estado local.

### Planejamento da troca remota PO ↔ LO SE

O usuário aceitou investigar uma nova variante, sem autorizar gravação.
Na implementação original, o duplo clique não se limita a trocar um byte:
o ramo `0x0800a018`–`0x0800a07a` atualiza a seleção, chama
`0x080150b8`, sinaliza o objeto em `0x2000033c`, envia um item à fila em
`0x200005e8` e sinaliza o objeto em `0x200005ec`. A variante existente muda
o salto que selecionaria LO fixo, preservando a lógica restante. Uma nova
implementação precisa preservar esses efeitos, os volumes independentes e
evitar acionar o menu ou interpretar repetição como duas trocas.

O parser também reconhece pares `0x30, valor` nos dois caminhos em
`0x08013226` e `0x080133f8`, mas armazena o valor em estado existente
(`0x20000678 + 0xd`). Ainda não se estabeleceu a semântica e a possibilidade
de colisão desse comando; **não é seguro reservá-lo** só porque passa pelo
parser. Tampouco se deve reutilizar valores de volume fora da faixa do Mac
sem avaliar outros hosts e efeitos sobre o comportamento original.

O conjunto atual foi reexecutado com Unicorn: 86 testes passaram. Isso
estabelece uma linha de base offline, não valida a proposta nova, a troca
analógica nem a leitura de estado. Até essa etapa nenhuma imagem nova havia
sido gerada ou gravada.

### Candidato offline de seleção remota

Depois dessa análise foi criado, mas **não instalado**, o candidato
`M79-REMOTE-OUTPUT-PO-LOSE-OFFLINE-UNVERIFIED.hex`:

- HEX SHA-256 `1999231aee9cfb4c2e1401808aae97a2dfb9c77d04c3123cf071c58bee89b93b`.
- Binário SHA-256 `1bde73a21e469df49edaf23bafced21862d27900e11d6f289af16c2b53e09f98`;
  193.476 bytes, `0x08008000`–`0x080373C3`, ocupando 95 páginas de 2 KiB
  (`0x08008000`–`0x080377FF`). Round-trip Intel HEX confirmado.
- Gerado do M79 original, preservando a variante da curva Mac; dois hooks
  adicionais em `0x08013240` e `0x080134C0` reconhecem **somente** os quadros
  I²C exatos `7F A1` (PO) e `7F A2` (LO SE). Outros dados mantêm o parser
  original. Os valores são uma extensão nova, não comandos documentados.
- A seleção é explícita e idempotente. O handler usa a fila da interface e
  reproduz os efeitos identificados do duplo clique: seleção, redesenho,
  sinalização, fila de persistência e temporizador. Com menu aberto ou tela
  fora de `0..2`, ou estado LO fixo inesperado, o evento é descartado.
  Uma resposta HID não confirma enfileiramento ou mudança da saída.
- `test_m79_remote_output.py` cobre os dois caminhos reais do parser em
  Unicorn, mensagens não correspondentes, falha da fila, repetição, troca
  nos dois sentidos, preservação dos volumes e chamadas auxiliares simuladas.
  Os 86 testes anteriores e seis novos passaram. As chamadas auxiliares são
  substituídas por stubs: não comprovam scheduler, fila real, relés, áudio ou
  persistência no aparelho.
- O helper `sa9312-select-output.swift` foi apenas verificado pelo compilador.
  Ele envia, após controle positivo da EEPROM, o formato HID de escrita
  anteriormente usado para volume, mas com `7F A1`/`7F A2`; esses novos
  quadros **não foram testados no hardware**. O helper não consegue
  identificar independentemente qual firmware está instalado.
- Não resolve leitura de estado. Não modifica o gravador nem constitui
  autorização para apagar ou gravar. Para qualquer gravação, obter autorização
  explícita para este hash e conferir modelo, bootloader, endereço e páginas.
- **Gravação posteriormente autorizada:** em modo update, o bootloader
  `28e9:028b` respondeu base `0x08008000`; os hashes acima foram conferidos.
  Foram apagadas 95 páginas com ACK `02 01` e enviados 193.476 bytes com ACK
  `02 02`. Não houve leitura independente da flash. Reinício e teste remoto
  foram solicitados; não inferir sucesso funcional pelo ACK.
- Após o usuário informar o reinício, foi enviado um comando de seleção LO SE
  (`01 72 11 98 D6 7F 00 01 A2 ...`). Controle positivo da EEPROM retornou
  `WTC` e sequência `0x71`; a ponte respondeu sequência `0x72` e tamanho zero.
  O usuário confirmou a mudança para **LO SE** no visor. Em seguida foi
  enviado `01 72 11 98 D6 7F 00 01 A1 ...`; a ponte respondeu e o usuário
  confirmou a mudança para **PO** no visor. A preservação efetiva dos dois
  volumes e o efeito analógico ainda precisam de confirmação no aparelho.

### Candidato offline com alternância

`M79-REMOTE-TOGGLE-OFFLINE-UNVERIFIED.hex` mantém as seleções explícitas e
adiciona o quadro I²C `7F A3`, correspondente a
`01 72 11 98 D6 7F 00 01 A3 00 00 00 00 00 00 00`, para alternar PO ↔ LO SE.
O handler decide o destino pelo estado GD32 no momento do consumo do evento.
Ao contrário dos comandos explícitos, **toggle não é idempotente**: dois
envios alternam duas vezes; o helper nunca repete automaticamente após erro.

- HEX SHA-256 `9697d5a8ca18e6f4510ac7692ff698333a4aee2204a8b38af009e5ec989b25b0`;
  binário SHA-256 `603828694cfb7f5b8326e59fda05258946366f5b58ee945471475f8c143e4c7b`.
- 193.488 bytes, `0x08008000`–`0x080373CF`, 95 páginas de 2 KiB;
  round-trip Intel HEX confirmado.
- 86 testes de regressão e nove testes da variante passaram offline,
  incluindo ambos os sentidos, duas alternâncias e descarte em menu.
  USB, agendamento real, relés e áudio não são emulados.
- A imagem **não foi enviada**. Ela não implementa leitura de saída nem
  volume; sua gravação exige autorização específica.

### Candidato offline com alternância e passos de volume

`M79-REMOTE-TOGGLE-STEPS-OFFLINE-UNVERIFIED.hex` substitui o candidato apenas
de alternância: inclui seleção explícita, toggle e passos de volume em uma
única imagem. Além dos códigos `7F A1` (PO), `7F A2` (LO SE) e `7F A3`
(alternar), acrescenta `7F A4` (um passo acima) e `7F A5` (um passo abaixo).
O GD32 enfileira eventos próprios e, no contexto da interface, encaminha-os
aos eventos originais do knob `0x0D` e `0x0C`. Isso opera no volume local da
saída ativa, sem precisar ler seu valor nem mover o slider UAC. Eventos são
descartados com menu aberto, tela fora de `0..2` ou saída não reconhecida.
Na tela 2, o handler original pode adiar o passo para a próxima iteração;
a fila e o agendamento reais não são emulados. Não repetir toggle ou passo
automaticamente após timeout: são comandos não idempotentes.

- HEX SHA-256 `09984a189290eda884076b4aedd2c85968ce2c5646d10d9d0a226554a9b02b2e`;
  binário SHA-256 `e5a4778d9346e6317c7881b712cfc2176c661a7a218b31a51c506817dc97c92b`.
- 193.568 bytes, `0x08008000`–`0x0803741F`, 95 páginas de 2 KiB;
  round-trip Intel HEX confirmado.
- 86 testes de regressão e 14 testes da variante passaram offline, incluindo
  o handler original do knob, as duas saídas, limites 0/99, o passo adiado,
  toggle e os dois parsers. `sa9312-select-output.swift` aceita `up` e
  `down` apenas com `--installed-remote-steps-candidate`. Não há leitura de
  estado nem teste em hardware.
- **Gravação autorizada:** `28e9:028b` reportou base `0x08008000`, os
  hashes e 95 páginas foram conferidos; apagamento respondeu `02 01` e o
  envio de 193.568 bytes respondeu `02 02`. Sem leitura independente;
  reinício e teste físico ainda pendentes.

Para avançar, obter firmware/documentação específica da FiiO/Savitech ou
identificar um transporte bidirecional verificável sem enviar comandos
desconhecidos. Um helper no Mac só leria o UAC atual até que exista um caminho
de retorno do GD32; um patch apenas no GD32 não garante que a ponte USB o
exponha. Qualquer nova gravação exige autorização específica.

## Pesquisa externa: SA9312L e HID/I²C

- [Datasheet público SA9312L](https://pawpaw.cn/media/documents/2022-12/SA9312L_V10_201709041.pdf):
  descreve HID, I²C e EEPROM; informa que o chip carrega firmware da EEPROM,
  mas não documenta comandos HID do K11 R2R.
- [Fosi MD3 — notas do SA9312L](https://github.com/benevolentfutures/fosi-md3/blob/HEAD/docs/savitech.md):
  autores relatam leitura de EEPROM por HID no MD3 usando protocolo derivado
  do atualizador FiiO Q11, e especulam se o protocolo poderia endereçar outros
  dispositivos I²C. Não testaram essa hipótese; o MD3 não é o K11. O projeto
  infere ROM para código e EEPROM para configuração, hipótese diferente da
  interpretação do datasheet e de outros projetos.
- [Fosi DS2 — firmware/EEPROM](https://github.com/M0Rf30/fosi-ds2-pipewire-config/blob/main/docs/firmware.md):
  autores relatam que o DS2 aceita o comando de leitura, mas não obtiveram
  resposta adequada, e alertam que comandos desconhecidos podem escrever na
  EEPROM ou entrar em modo de programação. As conclusões são do DS2, não do K11.
- [JM98MAX-PEQ](https://github.com/erikyo/JM98MAX-PEQ) relata túnel HID→I²C
  para configurar o DAC de outro produto. Esse projeto usa report ID `0x4B`,
  diferente dos IDs observados no descritor normal do K11; não estabelece
  compatibilidade. Não usar comandos ou firmware desses aparelhos no K11.

Depois dessa pesquisa externa, o comando de leitura derivado do Q11 foi
testado no K11 exclusivamente com alvo `0xA0`; as observações e os limites
estão registrados na seção de investigação da EEPROM acima.
