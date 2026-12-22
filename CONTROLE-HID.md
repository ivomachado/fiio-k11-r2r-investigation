# Controle do FiiO K11 R2R pelo Mac

## Estado e limites

A imagem mais recente enviada é
`M79-HID-ONLY-EXACT-VOLUME-OFFLINE-UNVERIFIED.hex`. O bootloader confirmou
apagamento e envio, mas a flash não foi lida de volta; reinício e testes no
aparelho ainda estão pendentes. Na imagem anterior, seleção, toggle e passos
foram exercitados e os resultados conferidos por leituras de estado;
o visor não foi observado independentemente em cada passo. O usuário testou
o volume no áudio de PO; LO SE é considerado provável, mas não foi testado.
Mute está fora do escopo atual.

O controle funciona pelo HID normal `2972:0099`, sem mexer no slider UAC do
Mac. O SA9312L recebe o relatório e encaminha bytes por I²C ao GD32. O
firmware GD32 modificado interpreta esses bytes e executa a ação na tarefa
da interface.

Na imagem anterior, o Mac conseguiu ler a saída ativa e os volumes locais;
essa leitura foi preservada na nova variante, ainda sem teste físico. Uma
resposta HID a um comando de escrita, sozinha, não confirma que o GD32
executou a ação; é preciso consultar o estado ou observar o aparelho.

## Comandos disponíveis

Na variante mais recente, o helper aceita:

```sh
swift sa9312-select-output.swift --installed-exact-volume-candidate po
swift sa9312-select-output.swift --installed-exact-volume-candidate lo-se
swift sa9312-select-output.swift --installed-exact-volume-candidate toggle
swift sa9312-select-output.swift --installed-exact-volume-candidate up
swift sa9312-select-output.swift --installed-exact-volume-candidate down
swift sa9312-select-output.swift --installed-exact-volume-candidate set 23
```

| Comando | Ação pretendida | Repetição |
| --- | --- | --- |
| `po` | Selecionar PO | Idempotente: PO já ativo continua em PO |
| `lo-se` | Selecionar LO SE (PRE) | Idempotente: LO SE já ativo continua em LO SE |
| `toggle` | Alternar entre PO e LO SE | Cada execução alterna novamente |
| `up` | Subir um passo do knob na saída ativa | Cada execução acrescenta um passo |
| `down` | Descer um passo do knob na saída ativa | Cada execução reduz um passo |
| `set N` | Definir nível local exato `0..99` | Repetir o mesmo nível não altera novamente |

O helper **não identifica qual imagem está instalada**. Use a opção
`--installed-exact-volume-candidate` somente após instalar a imagem
correspondente. Ele envia um controle positivo de leitura da EEPROM antes do
comando, valida o descritor e a sequência da resposta e não repete comandos
automaticamente. Em caso de timeout, o comando pode ter sido executado:
repetir `toggle`, `up` ou `down` pode produzir uma segunda ação.

Os eventos remotos são descartados com menu aberto, tela fora de `0..2` ou
estado de saída não reconhecido. Na tela 2, a lógica original do knob pode
adiar um passo até a próxima iteração da interface. As duas saídas mantêm
seus volumes locais separados; a preservação foi observada nas leituras
durante trocas e passos no aparelho.

## Consultar a saída e o volume

```sh
swift sa9312-readback-probe.swift --installed-exact-volume-candidate --active-only
```

A opção `--active-only` mostra somente a saída ativa e seu volume. Sem ela,
o helper mostra também os dois volumes locais, a entrada e as flags. O quadro
transmitido pelo aparelho contém sempre ambos os volumes; a opção filtra
apenas o que é mostrado. O helper valida sequência, tamanho, assinatura,
versão, limites e XOR e não repete a leitura automaticamente.

## Protocolo dos relatórios

Cada linha abaixo é um Output report ID `1` com **16 bytes incluindo o ID**.
`SS` é um número de sequência não zero, escolhido pelo cliente; o helper usa
`72` para o comando. Os campos fixos observados para esta escrita são
`11 98 D6 7F 00 01`. O byte final significativo é encaminhado após `7F`
como um quadro I²C de dois bytes ao GD32.

| Ação | Relatório HID |
| --- | --- |
| PO | `01 SS 11 98 D6 7F 00 01 A1 00 00 00 00 00 00 00` |
| LO SE | `01 SS 11 98 D6 7F 00 01 A2 00 00 00 00 00 00 00` |
| Alternar | `01 SS 11 98 D6 7F 00 01 A3 00 00 00 00 00 00 00` |
| Um passo acima | `01 SS 11 98 D6 7F 00 01 A4 00 00 00 00 00 00 00` |
| Um passo abaixo | `01 SS 11 98 D6 7F 00 01 A5 00 00 00 00 00 00 00` |
| Volume exato | `01 SS 11 98 D6 7F 00 01 NN 00 00 00 00 00 00 00` (`NN` de `00` a `63` hexadecimal) |

Na variante mais recente, o GD32 reconhece mensagens completas `7F A1` a
`7F A5` e `7F NN` com nível `0..99`. Ele enfileira um evento específico
para a tarefa da interface.
Os comandos de seleção reproduzem os efeitos identificados do duplo clique;
os de passo são convertidos nos eventos originais do knob, `0D` para cima e
`0C` para baixo. Esses números são eventos internos do GD32, não relatórios
HID independentes.

O helper espera um Input report ID `1` de 32 bytes, com `SS` na posição 7 e
tamanho zero na posição 8, usando índices iniciados em zero. Relatórios com
outra sequência são ignorados. A resposta indica que a ponte respondeu, não
que a fila aceitou o pedido ou que a saída/volume mudou.

## Volume absoluto por UAC nas variantes anteriores

Na variante anterior foi testado no visor um comando de volume absoluto pelo
mesmo transporte, usando o parser UAC existente:

```text
01 SS 11 98 D6 20 00 01 VV 00 00 00 00 00 00 00
```

`VV` é um valor UAC assinado em complemento de dois: `D0`, por exemplo,
representa −48 dB e levou o visor de PO a 6 na imagem da curva Mac anterior.
O GD32 transforma a atenuação `a` na curva
`round(99 × ((63 − min(a, 63)) / 63)²)`, respeitando as condições da
interface e a saída ativa. Há 64 valores de atenuação nessa faixa, não 100
posições independentes. Os comandos `up`/`down`, por outro lado, usam um
passo local do knob.

A nova variante enviada oferece os 100 níveis diretamente pelo HID e foi
projetada para deixar o volume UAC sem efeito em PO/LO SE na entrada USB.
O teste físico ainda está pendente. Nela, `NN` é o nível inteiro de 0 a 99,
não atenuação em dB:

```text
01 SS 11 98 D6 7F 00 01 NN 00 00 00 00 00 00 00
```

Após reiniciar na variante enviada, o helper aceita, por exemplo:

```sh
swift sa9312-select-output.swift --installed-exact-volume-candidate set 23
```

Essa variante não remove o slider do macOS: os descritores USB são
apresentados pela ponte SA9312L e não foram modificados.

Na variante anterior, o valor UAC `00` correspondia ao topo da faixa e podia
levar a saída ativa a **99**. No novo comando `7F NN`, `NN=00` significa
nível local 0 e `NN=63` hexadecimal significa 99. Nível zero como silêncio
e o caminho de mute não foram validados de ponta a ponta.

## Referências

- `sa9312-select-output.swift`: helper macOS para seleção, alternância e
  passos; não faz leitura de estado nem repete pedidos automaticamente.
- `sa9312-readback-probe.swift`: leitura experimental de saída e volumes.
- `exercise_k11_controls.py`: exercício físico limitado a três ciclos,
  executado somente quando explicitamente solicitado.
- `m79-remote-output.s`: reconhecimento dos comandos e despacho remoto.
- `m79-absolute-hooks.s`: mapeamento do volume absoluto e integração com a
  fila da interface.
- `test_m79_remote_steps.py` e `test_m79_lo_se.py`: testes offline.
- `fiio-k11-r2r.md`: hashes, histórico de gravação, evidências e limitações.
