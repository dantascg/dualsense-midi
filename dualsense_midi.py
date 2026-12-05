"""
DualSense -> MIDI (v1.3)
Le o controle do PS5 (Bluetooth ou cabo) e manda notas/CC MIDI
para uma porta virtual (loopMIDI), pra tocar o Serato Sample no FL Studio.

Uso:  python dualsense_midi.py
Config: edite config.json (mesma pasta).
"""
import json
import math
import os
import sys
import time

import ctypes
from ctypes import wintypes

import pygame
from pygame._sdl2 import controller as sdl_controller

# relatorio completo por Bluetooth (necessario pra luz, vibracao e giroscopio)
os.environ.setdefault("SDL_JOYSTICK_HIDAPI_PS5_RUMBLE", "1")

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(AQUI, "config.json")

# Nomes legiveis -> codigo do botao no SDL (layout de PlayStation)
BOTOES = {
    "cross": pygame.CONTROLLER_BUTTON_A,
    "circle": pygame.CONTROLLER_BUTTON_B,
    "square": pygame.CONTROLLER_BUTTON_X,
    "triangle": pygame.CONTROLLER_BUTTON_Y,
    "up": pygame.CONTROLLER_BUTTON_DPAD_UP,
    "down": pygame.CONTROLLER_BUTTON_DPAD_DOWN,
    "left": pygame.CONTROLLER_BUTTON_DPAD_LEFT,
    "right": pygame.CONTROLLER_BUTTON_DPAD_RIGHT,
    "l1": pygame.CONTROLLER_BUTTON_LEFTSHOULDER,
    "r1": pygame.CONTROLLER_BUTTON_RIGHTSHOULDER,
    "l3": pygame.CONTROLLER_BUTTON_LEFTSTICK,
    "r3": pygame.CONTROLLER_BUTTON_RIGHTSTICK,
    "create": pygame.CONTROLLER_BUTTON_BACK,
    "options": pygame.CONTROLLER_BUTTON_START,
    "ps": pygame.CONTROLLER_BUTTON_GUIDE,
    "mic": 15,       # botao do microfone (SDL_CONTROLLER_BUTTON_MISC1)
    "touchpad": 20,  # clique do touchpad (SDL_CONTROLLER_BUTTON_TOUCHPAD)
}
CODIGO_PARA_NOME = {v: k for k, v in BOTOES.items()}

EIXOS = {
    pygame.CONTROLLER_AXIS_LEFTX: "lx",
    pygame.CONTROLLER_AXIS_LEFTY: "ly",
    pygame.CONTROLLER_AXIS_RIGHTX: "rx",
    pygame.CONTROLLER_AXIS_RIGHTY: "ry",
    pygame.CONTROLLER_AXIS_TRIGGERLEFT: "l2",
    pygame.CONTROLLER_AXIS_TRIGGERRIGHT: "r2",
}


def carregar_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


class MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD),
                ("vDriverVersion", wintypes.UINT), ("szPname", wintypes.WCHAR * 32),
                ("wTechnology", wintypes.WORD), ("wVoices", wintypes.WORD),
                ("wNotes", wintypes.WORD), ("wChannelMask", wintypes.WORD),
                ("dwSupport", wintypes.DWORD)]


class SaidaMIDI:
    """Saida MIDI usando a API nativa do Windows (winmm). Nao precisa compilar nada."""

    def __init__(self, indice):
        self.winmm = ctypes.WinDLL("winmm")
        self.handle = wintypes.HANDLE()
        r = self.winmm.midiOutOpen(ctypes.byref(self.handle), indice, 0, 0, 0)
        if r != 0:
            raise RuntimeError(f"midiOutOpen falhou (codigo {r}). A porta esta em uso?")

    def enviar(self, status, d1, d2):
        self.winmm.midiOutShortMsg(self.handle, status | (d1 << 8) | (d2 << 16))

    def close(self):
        self.winmm.midiOutReset(self.handle)
        self.winmm.midiOutClose(self.handle)


def listar_portas():
    winmm = ctypes.WinDLL("winmm")
    nomes = []
    for i in range(winmm.midiOutGetNumDevs()):
        caps = MIDIOUTCAPSW()
        winmm.midiOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps))
        nomes.append(caps.szPname)
    return nomes


def abrir_porta(nome_procurado):
    portas = listar_portas()
    for i, p in enumerate(portas):
        if nome_procurado.lower() in p.lower():
            print(f"[MIDI] Saida: {p}")
            return SaidaMIDI(i)
    print(f"[ERRO] Porta MIDI com '{nome_procurado}' nao encontrada.")
    print("       Portas disponiveis:", portas or "(nenhuma)")
    print("       Abra o loopMIDI e crie uma porta com esse nome.")
    input("Enter pra sair...")
    sys.exit(1)


class Acelerometro:
    """Le o sensor de movimento direto da SDL2.dll que vem com o pygame-ce
    (o pygame nao expoe os sensores do controle)."""

    ACCEL = 1  # SDL_SENSOR_ACCEL

    def __init__(self, pad):
        sdl = ctypes.CDLL(os.path.join(os.path.dirname(pygame.__file__), "SDL2.dll"))
        sdl.SDL_GameControllerFromInstanceID.argtypes = [ctypes.c_int32]
        sdl.SDL_GameControllerFromInstanceID.restype = ctypes.c_void_p
        sdl.SDL_GameControllerSetSensorEnabled.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        sdl.SDL_GameControllerGetSensorData.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_float), ctypes.c_int]
        self.sdl = sdl
        self.ptr = sdl.SDL_GameControllerFromInstanceID(pad.as_joystick().get_instance_id())
        if not self.ptr or sdl.SDL_GameControllerSetSensorEnabled(self.ptr, self.ACCEL, 1) != 0:
            raise RuntimeError("o controle nao liberou o sensor")
        self.dados = (ctypes.c_float * 3)()

    def ler(self):
        """(x, y, z) ou None. x = direita, y = pra cima, z = na sua direcao."""
        if self.sdl.SDL_GameControllerGetSensorData(self.ptr, self.ACCEL, self.dados, 3) != 0:
            return None
        x, y, z = self.dados
        return None if x == y == z == 0 else (x, y, z)


class Ponte:
    def __init__(self, cfg):
        self.cfg = cfg
        self.midi = abrir_porta(cfg["porta_midi"])
        self.canal = cfg["canal_midi"] - 1
        self.banco = 0
        self.oitava = 0
        self.notas_ativas = {}  # nome_entrada -> nota tocando
        self.gatilho_apertado = {"l2": False, "r2": False}
        self.ultimo_cc = {}
        self.ultimo_bend = None
        self.pad = None
        # estado dos analogicos: {"l": [x, y], "r": [x, y]} em -1..1 (y pra cima = +)
        self.stick = {"l": [0.0, 0.0], "r": [0.0, 0.0]}
        self.knob_angulo = {"l": None, "r": None}
        self.knob_valor = {"l": 0.0, "r": 0.0}  # 0..1
        self.touch_x = 0.5
        # luz
        self.flash_cor = None
        self.flash_inicio = 0.0
        self.matiz = 0
        self.luz_atual = None
        self.proxima_luz = 0.0
        # movimento
        self.sensor = None
        self.movimento_ligado = False
        self.neutro = None
        self.inclinacao = None
        self.proximo_movimento = 0.0

    # ---------- MIDI ----------
    def nota(self, pad_idx):
        return (self.cfg["nota_base"] + self.banco * self.cfg["pads_por_banco"]
                + self.oitava * 12 + pad_idx)

    def note_on(self, entrada, pad_idx, vel):
        n = self.nota(pad_idx)
        if not 0 <= n <= 127:
            return
        self.notas_ativas[entrada] = n
        self.piscar(entrada, vel)
        self.midi.enviar(0x90 | self.canal, n, vel)
        print(f"  {entrada:>9} -> nota {n:3d} vel {vel:3d}  (P{self.banco + 1}, oitava {self.oitava:+d})")

    def note_off(self, entrada):
        n = self.notas_ativas.pop(entrada, None)
        if n is not None:
            self.midi.enviar(0x80 | self.canal, n, 0)

    def cc(self, numero, valor):
        valor = max(0, min(127, int(round(valor))))
        if self.ultimo_cc.get(numero) == valor:
            return
        self.ultimo_cc[numero] = valor
        self.midi.enviar(0xB0 | self.canal, numero, valor)

    def pitch_bend(self, v):
        """v de -1 a 1 (0 = centro)."""
        valor = max(0, min(16383, int(8192 + v * 8191)))
        if valor == self.ultimo_bend:
            return
        self.ultimo_bend = valor
        self.midi.enviar(0xE0 | self.canal, valor & 0x7F, valor >> 7)

    def soltar_tudo(self):
        for entrada in list(self.notas_ativas):
            self.note_off(entrada)

    def vibrar(self, forca, ms):
        if self.pad and self.cfg.get("vibrar", True):
            try:
                self.pad.rumble(forca, forca, ms)
            except Exception:
                pass

    # ---------- luz ----------
    def piscar(self, entrada, vel):
        luz = self.cfg.get("luz", {})
        modo = luz.get("modo", "reativo")
        if modo == "reativo":
            cor = luz.get("cores_botoes", {}).get(entrada, [255, 255, 255])
        elif modo == "arco_iris":
            self.matiz = (self.matiz + 47) % 360  # cor nova a cada toque
            c = pygame.Color(0)
            c.hsva = (self.matiz, 100, 100, 100)
            cor = [c.r, c.g, c.b]
        else:
            return
        forca = 0.4 + 0.6 * vel / 127
        self.flash_cor = [v * forca for v in cor]
        self.flash_inicio = time.monotonic()
        self.proxima_luz = 0.0  # acende na hora

    def atualizar_luz(self, agora):
        luz = self.cfg.get("luz", {})
        if (luz.get("modo", "reativo") == "off" or agora < self.proxima_luz
                or not hasattr(self.pad, "set_led")):
            return
        self.proxima_luz = agora + 1 / 60  # nao entope o Bluetooth
        bancos = luz.get("cores_bancos") or [[0, 0, 255]]
        brilho = luz.get("brilho_parado", 0.25)
        fundo = [v * brilho for v in bancos[self.banco % len(bancos)]]
        cor = fundo
        if self.flash_cor:
            duracao = max(1, luz.get("duracao_ms", 250)) / 1000
            resto = 1 - (agora - self.flash_inicio) / duracao
            if resto > 0:
                cor = [f + (c - f) * resto for c, f in zip(self.flash_cor, fundo)]
            elif not self.notas_ativas:
                self.flash_cor = None
            else:
                cor = [c * 0.5 for c in self.flash_cor]  # segurando o botao
        cor = tuple(max(0, min(255, int(v))) for v in cor)
        if cor != self.luz_atual:
            self.luz_atual = cor
            try:
                self.pad.set_led(cor)
            except Exception:
                pass

    # ---------- movimento ----------
    def alternar_movimento(self):
        if not self.sensor:
            print("[MOVIMENTO] Sensor indisponivel.")
            return
        self.movimento_ligado = not self.movimento_ligado
        self.neutro = self.inclinacao = None  # a posicao atual vira o centro
        print(f"[MOVIMENTO] {'LIGADO' if self.movimento_ligado else 'desligado'}")
        self.vibrar(0.6, 150 if self.movimento_ligado else 50)

    def atualizar_movimento(self, agora):
        if not self.movimento_ligado or agora < self.proximo_movimento:
            return
        self.proximo_movimento = agora + 0.01  # 100 Hz
        dados = self.sensor.ler()
        if dados is None:
            return
        x, y, z = dados
        atual = [math.degrees(math.atan2(-x, math.hypot(y, z))),   # lados
                 math.degrees(math.atan2(-z, math.hypot(x, y)))]   # frente/tras
        if self.inclinacao is None:
            self.inclinacao = atual
            self.neutro = list(atual)
        else:  # suaviza o tremido da mao
            self.inclinacao = [a + (b - a) * 0.2 for a, b in zip(self.inclinacao, atual)]
        cfg = self.cfg.get("movimento", {})
        alcance = cfg.get("graus_para_maximo", 45)
        for i, eixo in enumerate(("lados", "frente")):
            numero = cfg.get("cc_" + eixo)
            if numero is None:
                continue
            v = max(-1.0, min(1.0, (self.inclinacao[i] - self.neutro[i]) / alcance))
            if cfg.get("inverter_" + eixo, False):
                v = -v
            self.cc(numero, 63.5 + v * 63.5)

    # ---------- bancos e oitavas ----------
    def trocar_banco(self, delta):
        self.soltar_tudo()
        self.banco = (self.banco + delta) % self.cfg["bancos"]
        self.flash_cor = None
        self.proxima_luz = 0.0
        print(f"[BANCO] P{self.banco + 1}")
        self.vibrar(0.3, 80 * (self.banco + 1))

    def trocar_oitava(self, delta):
        lim = self.cfg["oitava_limite"]
        nova = max(-lim, min(lim, self.oitava + delta))
        if nova == self.oitava:
            self.vibrar(0.8, 40)  # bateu no limite
            return
        self.soltar_tudo()
        self.oitava = nova
        print(f"[OITAVA] {self.oitava:+d}")
        self.vibrar(0.2 if delta < 0 else 0.5, 60)

    # ---------- analogicos ----------
    def atualizar_stick(self, lado):
        modo_cfg = self.cfg["analogicos"][lado]
        modo = modo_cfg["modo"]
        x, y = self.stick[lado]
        mag = math.hypot(x, y)

        if modo == "pitch":
            # mola: Y do analogico = pitch bend, solta e volta pro centro
            zona = self.cfg["zona_morta"]
            v = 0.0 if abs(y) < zona else (y - math.copysign(zona, y)) / (1 - zona)
            self.pitch_bend(v)

        elif modo == "knob":
            # gira o analogico em circulo: anti-horario sobe, horario desce
            if mag < modo_cfg.get("raio_minimo", 0.6):
                self.knob_angulo[lado] = None  # soltou: o valor fica onde parou
                return
            ang = math.atan2(y, x)  # anti-horario = angulo crescente
            anterior = self.knob_angulo[lado]
            self.knob_angulo[lado] = ang
            if anterior is None:
                return
            d = ang - anterior
            if d > math.pi:
                d -= 2 * math.pi
            elif d < -math.pi:
                d += 2 * math.pi
            if modo_cfg.get("inverter", False):
                d = -d
            voltas = modo_cfg.get("voltas_para_maximo", 1.0)
            self.knob_valor[lado] = max(0.0, min(1.0, self.knob_valor[lado] + d / (2 * math.pi * voltas)))
            self.cc(modo_cfg["cc"], self.knob_valor[lado] * 127)

        elif modo == "xy":
            zona = self.cfg["zona_morta"]
            cx = 0.0 if abs(x) < zona else x
            cy = 0.0 if abs(y) < zona else y
            self.cc(modo_cfg["cc_x"], (cx + 1) / 2 * 127)
            self.cc(modo_cfg["cc_y"], (cy + 1) / 2 * 127)

    # ---------- eventos ----------
    def botao(self, codigo, apertou):
        nome = CODIGO_PARA_NOME.get(codigo)
        if nome is None:
            return
        if nome == self.cfg.get("movimento", {}).get("botao", "mic"):
            if apertou:
                self.alternar_movimento()
            return
        if nome == "touchpad" and self.cfg.get("touchpad_oitavas", True):
            if apertou:
                self.trocar_oitava(-1 if self.touch_x < 0.5 else +1)
            return
        if nome == self.cfg["botao_banco_menos"]:
            if apertou:
                self.trocar_banco(-1)
            return
        if nome == self.cfg["botao_banco_mais"]:
            if apertou:
                self.trocar_banco(+1)
            return
        pads = self.cfg["pads"]
        if nome in pads:
            if apertou:
                self.note_on(nome, pads.index(nome), self.cfg["velocity_botoes"])
            else:
                self.note_off(nome)

    def eixo(self, codigo, valor):
        nome = EIXOS.get(codigo)
        if nome is None:
            return
        if nome in ("l2", "r2"):
            frac = max(0.0, valor / 32767)
            cfg_cc = self.cfg["cc_gatilhos"]
            if nome in cfg_cc:
                self.cc(cfg_cc[nome], frac * 127)
            if nome in self.cfg["pads"]:
                limiar = self.cfg["limiar_gatilho"]
                if frac >= limiar and not self.gatilho_apertado[nome]:
                    self.gatilho_apertado[nome] = True
                    vel = max(1, min(127, int(40 + frac * 87)))
                    self.note_on(nome, self.cfg["pads"].index(nome), vel)
                elif frac < limiar * 0.6 and self.gatilho_apertado[nome]:
                    self.gatilho_apertado[nome] = False
                    self.note_off(nome)
            return
        lado = nome[0]  # "l" ou "r"
        v = max(-1.0, valor / 32767)
        if nome[1] == "x":
            self.stick[lado][0] = v
        else:
            self.stick[lado][1] = -v  # SDL: pra baixo e positivo; aqui pra cima = +
        self.atualizar_stick(lado)

    def touchpad(self, x, y):
        self.touch_x = x
        t = self.cfg.get("touchpad_xy")
        if t:
            self.cc(t["cc_x"], x * 127)
            self.cc(t["cc_y"], (1 - y) * 127)

    def desconectou(self):
        self.soltar_tudo()
        self.pitch_bend(0)
        # sem isso, um gatilho que caiu apertado engole o primeiro toque na volta
        self.gatilho_apertado = {"l2": False, "r2": False}
        self.stick = {"l": [0.0, 0.0], "r": [0.0, 0.0]}
        self.knob_angulo = {"l": None, "r": None}
        self.pad = self.sensor = self.flash_cor = None
        self.movimento_ligado = False

    # ---------- loop ----------
    def conectar(self):
        sdl_controller.init()
        for i in range(sdl_controller.get_count()):
            if sdl_controller.is_controller(i):
                self.pad = sdl_controller.Controller(i)
                print(f"[CONTROLE] Conectado: {self.pad.name}")
                self.luz_atual = None
                try:
                    self.sensor = Acelerometro(self.pad)
                except Exception as e:
                    self.sensor = None
                    print(f"[MOVIMENTO] Indisponivel: {e}")
                return True
        return False

    def rodar(self):
        pygame.init()
        print("Procurando controle... (pareie o DualSense no Bluetooth do Windows)")
        while not self.conectar():
            pygame.event.pump()
            time.sleep(1)
        print(f"[BANCO] P1  |  {self.cfg['botao_banco_menos']}/{self.cfg['botao_banco_mais']} trocam o banco"
              "  |  clique no touchpad: esquerda/direita = oitava  |  mic: movimento  |  Ctrl+C pra sair\n")

        clock = pygame.time.Clock()
        try:
            while True:
                for ev in pygame.event.get():
                    if ev.type == pygame.CONTROLLERBUTTONDOWN:
                        self.botao(ev.button, True)
                    elif ev.type == pygame.CONTROLLERBUTTONUP:
                        self.botao(ev.button, False)
                    elif ev.type == pygame.CONTROLLERAXISMOTION:
                        self.eixo(ev.axis, ev.value)
                    elif ev.type in (pygame.CONTROLLERTOUCHPADDOWN, pygame.CONTROLLERTOUCHPADMOTION):
                        if getattr(ev, "finger", 0) == 0:
                            self.touchpad(ev.x, ev.y)
                    elif ev.type == pygame.CONTROLLERDEVICEREMOVED:
                        print("[CONTROLE] Desconectado. Esperando voltar...")
                        self.desconectou()
                        while not self.conectar():
                            pygame.event.pump()
                            time.sleep(1)
                agora = time.monotonic()
                self.atualizar_movimento(agora)
                self.atualizar_luz(agora)
                clock.tick(1000)  # baixa latencia
        except KeyboardInterrupt:
            pass
        finally:
            self.soltar_tudo()
            self.pitch_bend(0)
            self.midi.close()
            print("\nTchau!")


if __name__ == "__main__":
    Ponte(carregar_config()).rodar()
