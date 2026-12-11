import asyncio
import json
import lgpio
import socket
import threading

import websockets
from gpiozero import Motor
from time import sleep, monotonic
from statistics import mean
from threading import Event, Lock


# ====================================================
# CONFIGURACAO DO BLUETOOTH COM O ESP32
# ====================================================

MAC_ESP32 = "B0:A7:32:15:11:2A"
CANAL_BLUETOOTH = 1

bluetooth_conectado = False
conexao_bluetooth = None


# ====================================================
# CONFIGURACAO WEBSOCKET COM O DASHBOARD FLUTTER (WI-FI)
# ====================================================

# O Raspberry Pi funciona como servidor WebSocket na rede local.
# O Flutter conecta em: ws://IP_DO_RASPBERRY:8765
HOST_WIFI = "0.0.0.0"
PORTA_WIFI = 8765
TIMEOUT_SITE = 4.0

thread_websocket = None

site_conectado = False
controle_pelo_site = False
ultimo_heartbeat_site = 0.0

# Ultimas leituras reais dos sensores frontais e traseiros.
distancias_atuais = {"Frontal": None, "Traseiro": None}
trava_sensores = Lock()


# ====================================================
# CONFIGURACAO DOS LEDS
# ====================================================

# GPIO24 (pino fisico 18): LED vermelho
# GPIO25 (pino fisico 22): LED verde
LED_VERMELHO = 24
LED_VERDE = 25


# ====================================================
# ESTADOS E SINCRONIZACAO ENTRE THREADS
# ====================================================

comando_atual = "PARADO"
# Identifica quem enviou o comando atual: ESP (Bluetooth) ou SITE (Wi-Fi).
origem_comando = "ESP"
trava_comando = Lock()
trava_estado = Lock()
encerrar = Event()
parar_thread_leds = Event()

thread_leds = None


# ====================================================
# CONFIGURACAO DOS SENSORES ULTRASSONICOS
# ====================================================

# Sensores ultrassonicos ativos: somente frontal e traseiro.
# Os sensores laterais (Direito e Esquerdo) foram desativados.
SENSORES = [
    ("Frontal", 5, 6),
    ("Traseiro", 16, 20)
]


# ====================================================
# PARAMETROS DOS SENSORES E DOS MOTORES
# ====================================================

AMOSTRAS_POR_SENSOR = 5
MIN_AMOSTRAS_VALIDAS = 3

DISTANCIA_LIMITE = 10.0       # centimetros
DISTANCIA_MINIMA = 2.0        # centimetros
DISTANCIA_MAXIMA = 400.0      # centimetros

# Velocidades para deslocamento reto (PWM: 0.0 a 1.0).
# Ajuste cada roda separadamente para compensar diferencas entre motores.
VELOCIDADE_FRENTE_ESQUERDO = 0.50
VELOCIDADE_FRENTE_DIREITO = 0.50
VELOCIDADE_TRAS_ESQUERDO = 0.50
VELOCIDADE_TRAS_DIREITO = 0.50

# Velocidade da roda que se movimenta durante cada curva.
# Curva para esquerda: roda direita movimenta; esquerda fica parada.
# Curva para direita: roda esquerda movimenta; direita fica parada.
VELOCIDADE_DOBRA_ESQUERDA = 0.50
VELOCIDADE_DOBRA_DIREITA = 0.50

# Duracao das curvas enviadas pelo site, em segundos.
# Curvas do ESP32 terminam quando o MPU-6050 atinge o angulo-alvo.
TEMPO_DOBRA_ESQUERDA = 0.7
TEMPO_DOBRA_DIREITA = 0.7

INTERVALO_MEDICOES = 0.065    # segundos
TIMEOUT_ECHO = 0.035          # segundos
VELOCIDADE_SOM_CM = 34300.0


# ====================================================
# VARIAVEIS DOS COMPONENTES
# ====================================================

motor_esquerdo = None
motor_direito = None
handle = None

# Estado do temporizador de curvas.
fim_curva = None
thread_timer_curvas = None
motores_ligados = False
ultimo_movimento_aplicado = "PARADO"

callbacks = []
pinos_reivindicados = []
capturas = {}


# ====================================================
# FUNCOES DE ESTADO DO SITE
# ====================================================

def registrar_heartbeat_site():
    """Registra que o site esta ativo na rede local."""
    global site_conectado
    global ultimo_heartbeat_site

    agora = monotonic()

    with trava_estado:
        if not site_conectado:
            print("Site conectado via Wi-Fi.")

        site_conectado = True
        ultimo_heartbeat_site = agora


def assumir_controle_site(comando="PARADO"):
    """O site assume diretamente o controle dos motores do Raspberry Pi."""
    global controle_pelo_site
    global comando_atual
    global fim_curva
    global origem_comando

    registrar_heartbeat_site()

    # Atualiza controle e comando de forma coordenada.
    # Uma repeticao do mesmo comando nao reinicia o temporizador da curva.
    with trava_estado:
        with trava_comando:
            mudou_para_site = not controle_pelo_site

            if mudou_para_site or comando_atual != comando or origem_comando != "SITE":
                parar_motores()
                comando_atual = comando
                fim_curva = None

            origem_comando = "SITE"
            controle_pelo_site = True

    print(f"Controle dos motores assumido pelo SITE. Comando: {comando}")


def devolver_controle_ao_esp():
    """Devolve o controle ao ESP32, sem intermediacao dele."""
    global controle_pelo_site
    global comando_atual
    global fim_curva
    global origem_comando

    with trava_estado:
        with trava_comando:
            comando_atual = "PARADO"
            fim_curva = None
            origem_comando = "ESP"
            parar_motores()
            controle_pelo_site = False

    print("Controle devolvido ao ESP32.")


def verificar_timeout_site():
    """Detecta a perda do site e devolve o controle ao ESP32."""
    global site_conectado
    global controle_pelo_site
    global comando_atual
    global fim_curva
    global origem_comando

    with trava_estado:
        expirou = (
            site_conectado
            and monotonic() - ultimo_heartbeat_site > TIMEOUT_SITE
        )

        if not expirou:
            return

        # A confirmacao e a troca de controle ocorrem sob os mesmos locks.
        with trava_comando:
            if monotonic() - ultimo_heartbeat_site <= TIMEOUT_SITE:
                return

            site_conectado = False
            controle_pelo_site = False
            comando_atual = "PARADO"
            fim_curva = None
            origem_comando = "ESP"
            parar_motores()

    print("Conexao Wi-Fi com o site perdida. Controle devolvido ao ESP32.")


# ====================================================
# CONTROLE DOS LEDS
# ====================================================

def atualizar_leds_continuamente():
    """Sinaliza separadamente o estado do Bluetooth e do controle pelo site."""

    while not parar_thread_leds.is_set():

        verificar_timeout_site()
        agora = monotonic()

        with trava_estado:
            bt_ativo = bluetooth_conectado
            site_ativo = site_conectado
            site_controla = controle_pelo_site

        # Site controla: verde apagado e vermelho continuamente aceso.
        if site_controla and site_ativo:
            verde = False
            vermelho = True

        # ESP controla e Bluetooth esta conectado.
        # Se o site tambem estiver conectado, fica pronto para assumir.
        elif bt_ativo:
            verde = True
            vermelho = False if site_ativo else (int(agora / 0.5) % 2 == 0)

        # Bluetooth ainda nao conectou: verde pisca procurando o ESP32.
        else:
            verde = int(agora / 0.5) % 2 == 0

            # Vermelho pisca procurando o site. Quando ambos estao
            # desconectados, os LEDs piscam alternadamente, nunca juntos.
            vermelho = (not verde) if not site_ativo else False

        try:
            lgpio.gpio_write(handle, LED_VERDE, 1 if verde else 0)
            lgpio.gpio_write(handle, LED_VERMELHO, 1 if vermelho else 0)
        except Exception as erro:
            print(f"Erro ao atualizar LEDs: {erro}")
            return

        parar_thread_leds.wait(0.05)


# ====================================================
# CAPTURA DO SINAL ECHO DOS ULTRASSONICOS
# ====================================================

class CapturaEco:

    def __init__(self):
        self.evento = Event()
        self.trava = Lock()
        self.inicio_ns = None
        self.duracao_ns = None

    def callback(self, chip, gpio, nivel, timestamp):
        with self.trava:
            if nivel == 1:
                self.inicio_ns = timestamp
                self.duracao_ns = None
            elif nivel == 0 and self.inicio_ns is not None:
                self.duracao_ns = timestamp - self.inicio_ns
                self.inicio_ns = None
                self.evento.set()

    def reiniciar(self):
        with self.trava:
            self.inicio_ns = None
            self.duracao_ns = None
            self.evento.clear()

    def obter_duracao(self):
        with self.trava:
            return self.duracao_ns


# ====================================================
# CONTROLE DOS MOTORES
# ====================================================

def parar_motores():
    global motores_ligados
    global ultimo_movimento_aplicado

    if motor_esquerdo is not None:
        motor_esquerdo.stop()
    if motor_direito is not None:
        motor_direito.stop()

    motores_ligados = False
    ultimo_movimento_aplicado = "PARADO"


def aplicar_movimento(movimento):
    """Aplica movimento com PWM individual para cada motor/direcao."""
    global motores_ligados
    global ultimo_movimento_aplicado

    if movimento == "PARADO":
        parar_motores()
        return

    if movimento == "FRENTE":
        motor_esquerdo.forward(VELOCIDADE_FRENTE_ESQUERDO)
        motor_direito.forward(VELOCIDADE_FRENTE_DIREITO)

    elif movimento == "TRAS":
        motor_esquerdo.backward(VELOCIDADE_TRAS_ESQUERDO)
        motor_direito.backward(VELOCIDADE_TRAS_DIREITO)

    elif movimento == "ESQUERDA":
        # CURVA A ESQUERDA:
        # Mantem a roda esquerda parada e movimenta a direita.
        motor_esquerdo.stop()
        motor_direito.forward(VELOCIDADE_DOBRA_ESQUERDA)

    elif movimento == "DIREITA":
        # CURVA A DIREITA:
        # Mantem a roda direita parada e movimenta a esquerda.
        motor_direito.stop()
        motor_esquerdo.forward(VELOCIDADE_DOBRA_DIREITA)

    else:
        parar_motores()
        return

    motores_ligados = True

    if ultimo_movimento_aplicado != movimento:
        print(f"MOVIMENTO DOS MOTORES: {movimento}")

    ultimo_movimento_aplicado = movimento


def monitorar_tempo_curvas():
    """Encerra por tempo apenas curvas comandadas pelo site.

    As curvas vindas do ESP32 permanecem ativas ate o ESP32 enviar
    COMANDO,PARAR, pois o proprio ESP32 mede o angulo do giro.
    """
    global comando_atual
    global fim_curva
    global origem_comando

    while not encerrar.wait(0.02):
        with trava_comando:
            if (
                origem_comando == "SITE"
                and comando_atual in ("ESQUERDA", "DIREITA")
                and fim_curva is not None
                and monotonic() >= fim_curva
            ):
                curva_finalizada = comando_atual
                comando_atual = "PARADO"
                fim_curva = None
                parar_motores()
                print(f"Curva {curva_finalizada} finalizada pelo tempo configurado.")


# ====================================================
# INTERPRETACAO DOS COMANDOS RECEBIDOS VIA BLUETOOTH
# ====================================================

def converter_comando(partes):
    """Converte comandos do ESP32 e do site para o mesmo formato interno.

    O ESP32 pode enviar, por exemplo:
        MOVIMENTO,FRENTE
        MOVIMENTO,TRAS
        MOVIMENTO,ESQUERDA
        MOVIMENTO,DIREITA
        MOVIMENTO,PARADO

    Os formatos antigos COMANDO,ESQUERDA/DIREITA e os comandos
    diretos usados pelo site tambem continuam aceitos.
    """

    partes = [str(parte).strip().upper() for parte in partes]

    if not partes:
        return None

    # Aceita um comando direto, como FRENTE, ESQUERDA ou PARADO.
    if len(partes) == 1:
        comando = partes[0]
        if comando in ("FRENTE", "TRAS", "ESQUERDA", "DIREITA"):
            return comando
        if comando in ("PARAR", "PARADO", "STOP"):
            return "PARADO"
        return None

    tipo = partes[0]
    acao = partes[1]

    # Frente, tras e curvas podem usar o mesmo prefixo MOVIMENTO.
    if tipo == "MOVIMENTO":
        if acao in ("FRENTE", "TRAS", "ESQUERDA", "DIREITA"):
            return acao
        if acao in ("PARAR", "PARADO", "STOP"):
            return "PARADO"

    # Mantem compatibilidade com a versao anterior do protocolo.
    if tipo == "COMANDO":
        if acao in ("ESQUERDA", "DIREITA"):
            return acao
        if acao in ("PARAR", "PARADO", "STOP"):
            return "PARADO"

    return None


def processar_comando_bluetooth(mensagem):
    global comando_atual
    global fim_curva
    global origem_comando

    mensagem = mensagem.strip().upper()
    novo_comando = converter_comando(mensagem.split(","))

    if novo_comando is None:
        print(f"Mensagem Bluetooth nao reconhecida: {mensagem}")
        return

    with trava_estado:
        site_controla = controle_pelo_site

    if site_controla:
        # O ESP32 nao interfere enquanto o site controla diretamente.
        print(f"Comando do ESP32 ignorado; site esta no controle: {mensagem}")
        return

    with trava_comando:
        # Mensagens repetidas do mesmo comando nao reiniciam o temporizador
        # enquanto a curva ja estiver em andamento.
        if novo_comando != comando_atual or origem_comando != "ESP":
            comando_atual = novo_comando
            fim_curva = None

        origem_comando = "ESP"

        print(
            f"Comando Bluetooth: {mensagem} -> movimento {novo_comando}"
        )

        if novo_comando == "PARADO":
            fim_curva = None
            parar_motores()


# ====================================================
# CONEXAO BLUETOOTH COM O ESP32
# ====================================================

def receber_bluetooth():
    global bluetooth_conectado
    global conexao_bluetooth
    global comando_atual
    global fim_curva
    global origem_comando

    while not encerrar.is_set():
        cliente = None

        try:
            print("\nProcurando o ESP32 por Bluetooth...")

            cliente = socket.socket(
                socket.AF_BLUETOOTH,
                socket.SOCK_STREAM,
                socket.BTPROTO_RFCOMM
            )
            cliente.settimeout(5)
            cliente.connect((MAC_ESP32, CANAL_BLUETOOTH))
            cliente.settimeout(1)

            conexao_bluetooth = cliente

            with trava_estado:
                bluetooth_conectado = True
                site_controla = controle_pelo_site

            if not site_controla:
                with trava_comando:
                    comando_atual = "PARADO"
                    fim_curva = None
                    origem_comando = "ESP"
                    parar_motores()

            print("Bluetooth conectado ao ESP32!")
            print("A conexao Wi-Fi com o site e independente do ESP32.")

            buffer = ""

            while not encerrar.is_set():
                try:
                    dados = cliente.recv(1024)

                    if not dados:
                        raise ConnectionError("Conexao Bluetooth encerrada.")

                    buffer += dados.decode("utf-8", errors="ignore")

                    while "\n" in buffer:
                        linha, buffer = buffer.split("\n", 1)
                        linha = linha.strip()
                        if linha:
                            processar_comando_bluetooth(linha)

                except socket.timeout:
                    continue

        except Exception as erro:
            if not encerrar.is_set():
                print(f"\nBluetooth desconectado: {erro}")

        finally:
            with trava_estado:
                bluetooth_conectado = False
                site_controla = controle_pelo_site

            # Se o site controla, a perda do Bluetooth nao deve interromper
            # o caminho direto Wi-Fi -> Raspberry Pi.
            if not site_controla:
                with trava_comando:
                    comando_atual = "PARADO"
                    fim_curva = None
                    origem_comando = "ESP"
                    parar_motores()

            if cliente is not None:
                try:
                    cliente.close()
                except Exception:
                    pass

            conexao_bluetooth = None

            if not encerrar.is_set():
                print("Nova tentativa de conexao Bluetooth em 3 segundos...")
                encerrar.wait(3)


# ====================================================
# SERVIDOR WEBSOCKET PARA O DASHBOARD FLUTTER
# ====================================================

def obter_ip_local():
    """Retorna o IPv4 usado pelo Raspberry Pi na rede local."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def montar_status_websocket():
    """Monta JSON compativel com ChairStatus.fromJson do Flutter."""
    with trava_estado:
        bt_ativo = bluetooth_conectado
        site_ativo = site_conectado
        site_controla = controle_pelo_site

    with trava_comando:
        comando = comando_atual

    with trava_sensores:
        distancias = dict(distancias_atuais)

    leituras_validas = [d for d in distancias.values() if d is not None]
    obstaculo = any(d <= DISTANCIA_LIMITE for d in leituras_validas)
    distancia_obstaculo = min(leituras_validas) if leituras_validas else None

    modo = "app" if site_controla else (
        "gesto" if bt_ativo else "desconhecido"
    )

    alertas = ["Obstáculo detectado"] if obstaculo else []
    sensores = [
        {
            "name": "Ultrassônico Frontal",
            "detail": "Distância frontal",
            "active": distancias["Frontal"] is not None,
            "value": f'{distancias["Frontal"]:.1f} cm'
                if distancias["Frontal"] is not None else None,
        },
        {
            "name": "Ultrassônico Traseiro",
            "detail": "Distância traseira",
            "active": distancias["Traseiro"] is not None,
            "value": f'{distancias["Traseiro"]:.1f} cm'
                if distancias["Traseiro"] is not None else None,
        },
    ]

    return {
        "type": "status",
        "battery": 0,
        "mode": modo,
        "state": "alerta" if obstaculo else "normal",
        "obstacle": obstaculo,
        "obstacle_distance_cm": distancia_obstaculo,
        "alerts": alertas,
        "sensors": sensores,
        "ip": obter_ip_local(),
        "bluetooth_conectado": bt_ativo,
        "site_conectado": site_ativo,
        "controle_pelo_site": site_controla,
        "comando_atual": comando,
    }


async def websocket_handler(websocket, path=None):
    """Recebe hello/command do Flutter e envia status periodicamente."""
    cliente_identificado = False
    print("Dashboard Flutter conectando via WebSocket...")

    try:
        while not encerrar.is_set():
            registrar_heartbeat_site()

            try:
                mensagem = await asyncio.wait_for(websocket.recv(), timeout=0.5)
                dados = json.loads(mensagem)

                if not isinstance(dados, dict):
                    await websocket.send(json.dumps({
                        "type": "error",
                        "reason": "Formato de mensagem invalido"
                    }))
                    continue

                tipo = dados.get("type")

                if tipo == "hello":
                    cliente_identificado = True
                    print("Dashboard Flutter conectado via WebSocket.")
                    await websocket.send(json.dumps(montar_status_websocket()))

                elif tipo == "command":
                    valor = str(dados.get("value", "")).strip().upper()
                    novo_comando = converter_comando(valor.split(","))

                    if novo_comando is None:
                        await websocket.send(json.dumps({
                            "type": "error",
                            "reason": f"Comando invalido: {valor}"
                        }))
                        continue

                    assumir_controle_site(novo_comando)

                elif tipo in ("heartbeat", "ping"):
                    registrar_heartbeat_site()

                else:
                    await websocket.send(json.dumps({
                        "type": "error",
                        "reason": f"Tipo de mensagem desconhecido: {tipo}"
                    }))

            except asyncio.TimeoutError:
                pass

            await websocket.send(json.dumps(montar_status_websocket()))

    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as erro:
        print(f"Erro na conexao WebSocket: {erro}")
    finally:
        if cliente_identificado:
            print("Dashboard Flutter desconectado.")
        devolver_controle_ao_esp()


async def executar_servidor_websocket():
    """Executa o servidor WebSocket."""
    async with websockets.serve(
        websocket_handler,
        HOST_WIFI,
        PORTA_WIFI,
        ping_interval=20,
        ping_timeout=20,
        max_size=8192,
    ):
        print(f"Servidor WebSocket ativo em ws://{HOST_WIFI}:{PORTA_WIFI}")
        await asyncio.Future()


def iniciar_servidor_websocket():
    asyncio.run(executar_servidor_websocket())


# ====================================================
# MEDICOES DOS SENSORES ULTRASSONICOS
# ====================================================

def medir_uma_vez(gpio_handle, pino_trig, captura):

    captura.reiniciar()

    lgpio.gpio_write(gpio_handle, pino_trig, 0)
    sleep(0.000002)

    lgpio.gpio_write(gpio_handle, pino_trig, 1)
    sleep(0.000012)
    lgpio.gpio_write(gpio_handle, pino_trig, 0)

    if not captura.evento.wait(TIMEOUT_ECHO):
        return None

    duracao_ns = captura.obter_duracao()
    if duracao_ns is None or duracao_ns <= 0:
        return None

    duracao_segundos = duracao_ns / 1_000_000_000
    distancia = duracao_segundos * VELOCIDADE_SOM_CM / 2

    if distancia < DISTANCIA_MINIMA or distancia > DISTANCIA_MAXIMA:
        return None

    return distancia


def medir_sensor(gpio_handle, nome, pino_trig, captura):

    leituras_validas = []

    for _ in range(AMOSTRAS_POR_SENSOR):
        distancia = medir_uma_vez(gpio_handle, pino_trig, captura)

        if distancia is not None:
            leituras_validas.append(distancia)

        sleep(INTERVALO_MEDICOES)

    quantidade = len(leituras_validas)

    if quantidade < MIN_AMOSTRAS_VALIDAS:
        return None, quantidade

    return mean(leituras_validas), quantidade


# ====================================================
# VERIFICACAO DE SEGURANCA DOS MOVIMENTOS
# ====================================================

def movimento_permitido(movimento, distancias):

    if movimento == "FRENTE":
        distancia = distancias["Frontal"]
        return distancia is not None and distancia > DISTANCIA_LIMITE

    if movimento == "TRAS":
        distancia = distancias["Traseiro"]
        return distancia is not None and distancia > DISTANCIA_LIMITE

    if movimento in ("ESQUERDA", "DIREITA"):
        # Com os sensores laterais desativados, as curvas somente sao
        # autorizadas quando os sensores frontal e traseiro estao validos
        # e sem obstaculos dentro do limite configurado.
        for nome in ("Frontal", "Traseiro"):
            distancia = distancias.get(nome)
            if distancia is None or distancia <= DISTANCIA_LIMITE:
                return False
        return True

    return False


def controlar_movimento(distancias):
    global comando_atual
    global fim_curva

    # Consulta o estado das conexoes e a origem do comando.
    with trava_estado:
        site_ativo = site_conectado
        site_controla = controle_pelo_site
        bt_ativo = bluetooth_conectado

    with trava_comando:
        origem = origem_comando

        # O site controla diretamente via Wi-Fi; caso contrario, exige Bluetooth.
        if site_controla:
            if not site_ativo:
                parar_motores()
                fim_curva = None
                return
        elif not bt_ativo:
            parar_motores()
            fim_curva = None
            return

        movimento = comando_atual

        if movimento == "PARADO":
            fim_curva = None
            parar_motores()
            return

        if not movimento_permitido(movimento, distancias):
            parar_motores()
            fim_curva = None

            # Para comandos do site, mantem o comportamento anterior: uma curva
            # bloqueada e cancelada exige novo comando. Para o ESP32, preserva
            # o comando recebido: se a leitura voltar a ficar segura, a curva
            # pode continuar; o ESP32 encerra o giro enviando COMANDO,PARAR.
            if movimento in ("ESQUERDA", "DIREITA") and origem == "SITE":
                comando_atual = "PARADO"

            print(
                "MOVIMENTO BLOQUEADO: obstaculo ou falha de leitura "
                "na direcao solicitada. Verifique os quatro sensores."
            )
            return

        if movimento in ("ESQUERDA", "DIREITA"):
            if origem == "ESP":
                # Nao aplicar temporizador nas curvas do ESP32.
                # O ESP32 mede o giro pelo MPU-6050 e envia COMANDO,PARAR
                # quando atingir o angulo configurado.
                fim_curva = None
                if ultimo_movimento_aplicado != movimento:
                    aplicar_movimento(movimento)
                return

            # Curvas comandadas pelo site continuam limitadas por tempo.
            if fim_curva is None:
                aplicar_movimento(movimento)
                duracao = (
                    TEMPO_DOBRA_ESQUERDA
                    if movimento == "ESQUERDA"
                    else TEMPO_DOBRA_DIREITA
                )
                fim_curva = monotonic() + duracao
            return

        # Movimentos retos permanecem ativos ate novo comando.
        fim_curva = None
        aplicar_movimento(movimento)


# ====================================================
# INICIALIZACAO E EXECUCAO PRINCIPAL
# ====================================================

try:

    # Valida os valores PWM configurados (faixa permitida: 0.0 a 1.0).
    velocidades_configuradas = {
        "VELOCIDADE_FRENTE_ESQUERDO": VELOCIDADE_FRENTE_ESQUERDO,
        "VELOCIDADE_FRENTE_DIREITO": VELOCIDADE_FRENTE_DIREITO,
        "VELOCIDADE_TRAS_ESQUERDO": VELOCIDADE_TRAS_ESQUERDO,
        "VELOCIDADE_TRAS_DIREITO": VELOCIDADE_TRAS_DIREITO,
        "VELOCIDADE_DOBRA_ESQUERDA": VELOCIDADE_DOBRA_ESQUERDA,
        "VELOCIDADE_DOBRA_DIREITA": VELOCIDADE_DOBRA_DIREITA,
    }
    for nome, valor in velocidades_configuradas.items():
        if not 0.0 <= valor <= 1.0:
            raise ValueError(f"{nome} deve estar entre 0.0 e 1.0")

    if TEMPO_DOBRA_ESQUERDA <= 0 or TEMPO_DOBRA_DIREITA <= 0:
        raise ValueError("Os tempos das curvas devem ser maiores que zero")

    # Motores: mesmos GPIOs do projeto.
    motor_esquerdo = Motor(forward=17, backward=18, pwm=True)
    motor_direito = Motor(forward=22, backward=23, pwm=True)
    parar_motores()

    # Abre o controlador GPIO.
    handle = lgpio.gpiochip_open(0)
    if handle < 0:
        raise RuntimeError(f"Erro ao abrir GPIO: {lgpio.error_text(handle)}")

    # LEDs: vermelho GPIO24; verde GPIO25.
    for pino_led in (LED_VERMELHO, LED_VERDE):
        resultado = lgpio.gpio_claim_output(handle, pino_led, 0)
        if resultado < 0:
            raise RuntimeError(
                f"Erro ao configurar LED GPIO {pino_led}: {lgpio.error_text(resultado)}"
            )
        pinos_reivindicados.append(pino_led)

    # Configura somente os sensores frontal e traseiro.
    # Os sensores ultrassonicos laterais nao sao inicializados nem lidos.
    for nome, pino_trig, pino_echo in SENSORES:
        resultado = lgpio.gpio_claim_output(handle, pino_trig, 0)
        if resultado < 0:
            raise RuntimeError(
                f"Erro no TRIG de {nome}: {lgpio.error_text(resultado)}"
            )
        pinos_reivindicados.append(pino_trig)

        resultado = lgpio.gpio_claim_alert(handle, pino_echo, lgpio.BOTH_EDGES)
        if resultado < 0:
            raise RuntimeError(
                f"Erro no ECHO de {nome}: {lgpio.error_text(resultado)}"
            )
        pinos_reivindicados.append(pino_echo)

        captura = CapturaEco()
        callback = lgpio.callback(
            handle,
            pino_echo,
            lgpio.BOTH_EDGES,
            captura.callback
        )
        callbacks.append(callback)
        capturas[nome] = captura

    # Inicia os LEDs.
    parar_thread_leds.clear()
    thread_leds = threading.Thread(
        target=atualizar_leds_continuamente,
        daemon=True
    )
    thread_leds.start()

    # Inicia monitor de tempo das curvas.
    thread_timer_curvas = threading.Thread(
        target=monitorar_tempo_curvas,
        daemon=True
    )
    thread_timer_curvas.start()

    # Inicia Bluetooth com o ESP32.
    thread_bluetooth = threading.Thread(
        target=receber_bluetooth,
        daemon=True
    )
    thread_bluetooth.start()

    # Inicia servidor WebSocket para comunicacao com o Flutter via Wi-Fi.
    thread_websocket = threading.Thread(
        target=iniciar_servidor_websocket,
        daemon=True
    )
    thread_websocket.start()
    sleep(0.5)

    print("========================================")
    print("          SMART CHAIR - RASPBERRY")
    print("========================================")
    print(f"Bluetooth ESP32: {MAC_ESP32}")
    print(f"WebSocket: ws://IP_DO_RASPBERRY:{PORTA_WIFI}")
    print("LED vermelho: GPIO24 | LED verde: GPIO25")
    print("Motores: GPIO17/18 e GPIO22/23")
    print("PWM frente: esquerdo={:.2f}, direito={:.2f}".format(
        VELOCIDADE_FRENTE_ESQUERDO, VELOCIDADE_FRENTE_DIREITO
    ))
    print("PWM tras: esquerdo={:.2f}, direito={:.2f}".format(
        VELOCIDADE_TRAS_ESQUERDO, VELOCIDADE_TRAS_DIREITO
    ))
    print("Curvas: esquerda {:.2f}s / direita {:.2f}s".format(
        TEMPO_DOBRA_ESQUERDA, TEMPO_DOBRA_DIREITA
    ))
    print("Sensores ultrassonicos ativos: Frontal e Traseiro.")
    print("Sensores laterais Direito e Esquerdo: DESATIVADOS.")
    print("Aguardando comandos do ESP32 ou do site...")

    # Monitoramento contínuo dos quatro sensores.
    while True:

        distancias = {}

        for nome, pino_trig, pino_echo in SENSORES:
            media, quantidade = medir_sensor(
                handle,
                nome,
                pino_trig,
                capturas[nome]
            )
            distancias[nome] = media

        with trava_sensores:
            distancias_atuais.update(distancias)

        for nome, distancia in distancias.items():
            if distancia is None:
                print(f"ATENCAO: Sensor {nome} sem leituras suficientes.")
            elif distancia <= DISTANCIA_LIMITE:
                print(f"OBSTACULO DETECTADO: {nome} ({distancia:.1f} cm)")

        controlar_movimento(distancias)
        sleep(0.05)


except KeyboardInterrupt:
    print("\nInterrupcao manual.")

except Exception as erro:
    print(f"\nERRO: {erro}")

finally:
    print("\nFinalizando sistema...")
    encerrar.set()
    parar_thread_leds.set()

    if thread_leds is not None and thread_leds.is_alive():
        thread_leds.join(timeout=1.0)

    if thread_timer_curvas is not None and thread_timer_curvas.is_alive():
        thread_timer_curvas.join(timeout=1.0)

    try:
        parar_motores()
    except Exception:
        pass

    if conexao_bluetooth is not None:
        try:
            conexao_bluetooth.close()
        except Exception:
            pass

    if motor_esquerdo is not None:
        motor_esquerdo.close()

    if motor_direito is not None:
        motor_direito.close()

    for callback in callbacks:
        try:
            callback.cancel()
        except Exception:
            pass

    if handle is not None and handle >= 0:
        for pino in pinos_reivindicados:
            try:
                lgpio.gpio_free(handle, pino)
            except Exception:
                pass

        try:
            lgpio.gpiochip_close(handle)
        except Exception:
            pass

    print("Motores parados.")
    print("GPIOs liberados.")
    print("Programa finalizado.")
