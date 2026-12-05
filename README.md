# DualSense MIDI

Transforma o controle do PS5 (Bluetooth ou cabo) num controlador MIDI pro FL Studio. Funciona com Serato Sample, FPC ou qualquer outro sampler/instrumento.

## 1. Instalar (uma vez)
1. **Python 3** em python.org. Na instalação, marque **"Add Python to PATH"**.
2. **loopMIDI** (tobias-erichsen.de/software/loopmidi.html). Abra o programa, digite `DualSense` no nome e clique em **+**.
3. **Parear o controle:** segure **PS + Create** até a luz piscar rápido. No Windows, vá em *Configurações → Bluetooth → Adicionar dispositivo* e escolha "Wireless Controller".

## 2. Rodar
Dê dois cliques no **iniciar.bat**. Na primeira vez ele instala as bibliotecas. Deixe essa janela aberta enquanto estiver tocando.

## 3. FL Studio
1. Em *Options → MIDI Settings → Input*, selecione **DualSense** e marque **Enable**.
2. Selecione o canal do Serato Sample no Channel Rack e toque normalmente.
3. Se as notas não baterem nos pads, mude `nota_base` no `config.json` (60 = C5 no FL). Toque um botão: a janela do script mostra qual nota foi enviada.

## Mapa padrão
| Pad | Botão | Pad | Botão |
|---|---|---|---|
| 1 | ✕ | 9 | L1 |
| 2 | ○ | 10 | R1 |
| 3 | □ | 11 | L2 (velocity = força do aperto) |
| 4 | △ | 12 | R2 (velocity = força do aperto) |
| 5–8 | ↓ → ← ↑ | 13–15 | L3, R3, PS |

- **Create / Options:** trocam o banco (P1 a P4, 16 chops cada). O controle vibra na troca.
- **Clique no touchpad:** lado esquerdo desce uma oitava e lado direito sobe uma (até ±3).
- **Analógico esquerdo = pitch bend.** Mexa pra cima ou pra baixo; quando solta, volta pro centro.
- **Analógico direito = modulação (CC 1) em modo knob.** Gire em círculo: no sentido anti-horário o valor sobe, no horário desce, e ele fica onde você soltar. Uma volta completa vai de 0 a 127 (ajuste em `voltas_para_maximo`).
- **CCs extras** (pra ligar a filtro, volume etc. no FL com *Link to controller*):
  - L2/R2 = CC 24/25
  - posição no touchpad X/Y = CC 26/27
  - inclinação do controle para os lados / frente e trás = CC 28/29 (com o movimento ligado)

## Movimento (inclinação)
Aperte o botão do **microfone** para ligar ou desligar. A posição em que o controle estiver na hora de ligar vira o centro (valor 64). Inclinar 45° leva ao máximo (ajuste em `graus_para_maximo`). Começa desligado, e ao desligar o valor fica onde estava.

Os dois eixos mexem juntos. Para ligar um só no FL, digite o número do CC na janela *Link to controller* ou coloque `null` no outro eixo no `config.json` enquanto liga.

## Luz do controle
Em `luz.modo` no `config.json`:
- `"reativo"`: cada botão pisca na sua cor (padrão).
- `"arco_iris"`: cor nova a cada toque.
- `"banco"`: só a cor do banco.
- `"off"`: o script não mexe na luz.

Parado, o controle fica na cor do banco: P1 azul, P2 vermelho, P3 verde, P4 roxo.

Cada analógico aceita os modos `"pitch"`, `"knob"` ou `"xy"` no `config.json`.
