# Contexto do projeto: DualSense MIDI

## Quem
Léo (Leonardo Dantas, GitHub **dantascg**). Produtor que ama samplear e chopar samples. Usa **FL Studio no Windows**, o **Serato Sample** e uma controladora de 32 teclas. Fala português informal: responda em português, direto e sem enrolação.

## Regras
- **Commits sem coautor.** Nunca adicione `Co-Authored-By` nem outra atribuição ao Claude. Autor: `Leonardo Dantas <dantascg@users.noreply.github.com>`.
- Repositório: https://github.com/dantascg/dualsense-midi (branch `main`).
- Edite direto na pasta do projeto no PC do Léo e faça commit e push a cada melhoria que funcionar.

## O que é
Uma ponte que transforma o controle do PS5 (DualSense) em controlador MIDI, **por Bluetooth** (com cabo também funciona). Ela manda as notas pra uma porta virtual do **loopMIDI** chamada `DualSense`, que o FL recebe como entrada MIDI (*Options → MIDI Settings → Input → DualSense → Enable*). Não coloque número de Port na saída DualSense, porque isso cria um loop. Já foi testada no PC do Léo e **funciona**.

A inspiração foi o "Gamepad Control", do sidebrain: um device de Max for Live, que só roda no Ableton Suite.

## Arquivos
- `dualsense_midi.py`: script principal.
- `config.json`: todo o mapeamento.
- `iniciar.bat`: instala o `pygame-ce` e roda o script.
- `README.md`: instruções para o usuário.

## Decisões técnicas (não desfazer)
- **Não usar `mido` nem `python-rtmidi`.** O `python-rtmidi` não tem wheel para o Python do Léo e tenta compilar, o que falha porque ele não tem compilador. A saída MIDI usa **winmm via ctypes** (`midiOutOpen` / `midiOutShortMsg`), na classe `SaidaMIDI`.
- O controle é lido com **pygame-ce** (`pygame._sdl2.controller`), que usa o mapeamento de gamepad do SDL. O código 20 é o clique do touchpad.
- O loop roda a 1000 Hz para ter baixa latência, e o script se reconecta sozinho se o controle cair.

## Mapeamento atual (v1.2)
- **Pads** (nota = `nota_base` 60 + banco×16 + oitava×12 + índice), nesta ordem: ✕ ○ □ △, ↓ → ← ↑, L1 R1 L2 R2, L3 R3 PS. A velocity dos botões é 110. L2 e R2 viram nota quando passam do limiar, com velocity pela força do aperto.
- **Create/Options:** banco −/+ (P1 a P4). O controle vibra na troca.
- **Clique no touchpad:** a metade esquerda desce uma oitava e a direita sobe uma (limite ±3).
- **Analógico esquerdo:** modo `pitch`. O eixo Y vira pitch bend de 14 bits e o analógico volta pro centro quando é solto.
- **Analógico direito:** modo `knob`. Girar em círculo no sentido anti-horário aumenta a modulação (CC 1) e no horário diminui. O valor fica onde o analógico parou, e uma volta vai de 0 a 127.
- Os modos possíveis para os analógicos são `pitch`, `knob` e `xy`.
- **CCs:** L2/R2 = 24/25 e posição X/Y no touchpad = 26/27.

## Próximos passos (ideias do Léo)
1. Mais ajustes na ponte, conforme ele for testando. Exemplos: usar o giroscópio, uma interface gráfica para mapear, cor da lightbar por banco.
2. **Sampler/chopper próprio**: um VST3 em **C++ com JUCE**, para substituir o Serato Sample. Teria carregar sample, waveform, chop automático por transiente e manual, 16 pads com ADSR, pitch, reverse e modos one-shot/gate, time-stretch e pitch shift (Rubber Band ou Signalsmith), e um **sequenciador** próprio. No começo ele recebe MIDI da ponte; ler o DualSense direto no plugin fica para depois. Separação de stems fica por último.
