# FiiO K11 R2R — investigação de firmware e controles

Investigação do firmware M79 e da ponte USB SA9312L para controlar a saída e o
volume local do K11 R2R pelo macOS. Consulte [as notas técnicas](fiio-k11-r2r.md)
e [os comandos HID](CONTROLE-HID.md) para resultados, limitações e testes.

**Experimental:** imagens de firmware não têm leitura independente de
verificação; a recuperação não foi comprovada. Cada gravação exige autorização
específica para a imagem. Uma leitura da EEPROM pode ter coincidido com um
travamento recuperado por reinicialização; novas leituras e gravações estão
suspensas até investigação. Os dumps não comprovam restauração.

O projeto separado `fiio-controller` e o checkout externo `kflasher` não fazem
parte deste repositório.
