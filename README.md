# 🦽 Smart Chair — Sistema de Controle de Cadeira de Rodas

Sistema de controle de uma cadeira de rodas motorizada que integra reconhecimento de gestos, sistemas embarcados e um aplicativo mobile para monitoramento e controle remoto.

O projeto utiliza um **ESP32 integrado ao sensor MPU6050** para interpretar os movimentos realizados pelo usuário, uma **Raspberry Pi** para processamento dos comandos e controle dos componentes físicos da cadeira, além de um aplicativo desenvolvido em **Flutter**, responsável pela interface de monitoramento e controle.

A arquitetura permite duas formas principais de interação: **controle por gestos e controle manual pelo aplicativo**.

---

## 📸 O Projeto

<!-- Adicione a imagem da cadeira na pasta images/ com o nome cadeira.jpg -->

<div align="center">
  <img src="images/cadeira.png" alt="Protótipo da Smart Chair" width="650">
  <p><em>Protótipo da cadeira de rodas motorizada desenvolvido no projeto.</em></p>
</div>

---

## 🏗️ Arquitetura do Sistema

O projeto é dividido em três módulos principais:

### 1. ESP32 + MPU6050 — Reconhecimento de Gestos

Responsável pela leitura dos dados do sensor inercial MPU6050 e pela interpretação dos movimentos realizados pelo usuário.

Principais funcionalidades:

- Leitura dos dados de aceleração e giroscópio do MPU6050.
- Obtenção dos ângulos de inclinação utilizados no reconhecimento dos gestos.
- Definição de limites de inclinação para identificação dos movimentos.
- Interpretação dos gestos direcionais.
- Envio das informações de movimento para a Raspberry Pi.

Exemplos de movimentos reconhecidos:

- Frente;
- Ré;
- Esquerda;
- Direita;
- Parar.

### 2. Raspberry Pi — Controle Central

Responsável pelo gerenciamento dos componentes físicos da cadeira e pelo processamento dos comandos recebidos.

Principais funcionalidades:

- Recebimento dos comandos provenientes do ESP32.
- Processamento dos comandos enviados pelo aplicativo Flutter.
- Controle dos motores por meio de driver e sinais PWM.
- Gerenciamento dos sensores.
- Controle dos LEDs de sinalização e status.
- Monitoramento das condições de funcionamento da cadeira.
- Comunicação bidirecional com o aplicativo.
- Envio periódico de informações para atualização do dashboard.

### 3. Flutter — Aplicativo e Dashboard

Aplicativo desenvolvido em Flutter para monitoramento e controle da cadeira de rodas.

Principais funcionalidades:

- Monitoramento do estado de funcionamento da cadeira.
- Recebimento periódico de informações da Raspberry Pi.
- Exibição do nível de bateria.
- Visualização do modo de operação.
- Exibição de alertas e informações dos sensores.
- Monitoramento de obstáculos.
- Envio de comandos manuais para a cadeira.
- Interface de controle direcional.

O aplicativo permite enviar comandos como:

- `frente`
- `tras`
- `esquerda`
- `direita`
- `parar`

---

## 🔄 Comunicação entre os Dispositivos

A comunicação entre o aplicativo Flutter e a Raspberry Pi utiliza **WebSocket**, com mensagens no formato JSON codificadas em UTF-8.

O servidor utiliza a porta `8765`.

### 1. Inicialização e Handshake

Antes de iniciar a troca de informações, o aplicativo estabelece uma conexão WebSocket com a Raspberry Pi e realiza uma identificação inicial.

O aplicativo envia:

```json
{
  "type": "hello",
  "token": "1234"
}
```

Em caso de sucesso, a Raspberry Pi responde:

```json
{
  "type": "hello_ok"
}
```

Caso a autenticação falhe:

```json
{
  "type": "error",
  "reason": "unauthorized"
}
```

Após a confirmação, a comunicação fica estabelecida.

### 2. Raspberry Pi → Flutter: Envio de Status

A Raspberry Pi envia informações de funcionamento para o aplicativo aproximadamente a cada 500 ms.

Exemplo de mensagem:

```json
{
  "type": "status",
  "battery": 78,
  "mode": "gesto",
  "state": "normal",
  "obstacle": false,
  "obstacle_distance_cm": null,
  "alerts": [],
  "ip": "192.168.0.123",
  "sensors": [
    {
      "name": "MPU-6050",
      "detail": "Movimento / Direção",
      "active": true
    },
    {
      "name": "Temperatura",
      "detail": "LM35",
      "active": true,
      "value": "22 °C"
    }
  ]
}
```

Informações transmitidas:

| Campo | Descrição |
|---|---|
| `battery` | Nível de bateria (0–100) |
| `mode` | Modo de operação: gesto, voz ou app |
| `state` | Estado do sistema |
| `obstacle` | Indicação de obstáculo |
| `obstacle_distance_cm` | Distância do obstáculo |
| `alerts` | Lista de alertas |
| `ip` | Endereço IP da Raspberry Pi |
| `sensors` | Informações dos sensores |

### 3. Flutter → Raspberry Pi: Envio de Comandos

O aplicativo também permite controlar diretamente a cadeira por meio do dashboard.

Exemplo de comando:

```json
{
  "type": "command",
  "value": "frente"
}
```

Comandos disponíveis:

| Comando | Ação |
|---|---|
| `frente` | Movimentar para frente |
| `tras` | Movimentar para trás |
| `esquerda` | Virar à esquerda |
| `direita` | Virar à direita |
| `parar` | Interromper o movimento |

Enquanto um botão de direção estiver pressionado, o aplicativo reenvia o comando a cada 150 ms.

### 4. Regras de Segurança

O controle de segurança é responsabilidade da Raspberry Pi.

O protocolo estabelece as seguintes regras:

- **Watchdog:** ausência de novos comandos por mais de 500 ms provoca a parada dos motores.
- **Parada imediata:** o comando `parar` deve interromper o movimento imediatamente.
- **Desconexão:** a perda de conexão com o cliente provoca a parada.
- **Detecção de obstáculos:** obstáculos a menos de 30 cm durante o movimento para frente provocam parada automática e geração de alerta.
- **Segurança independente:** o aplicativo não deve ser considerado o único mecanismo de proteção.

---

## 🗂️ Organização do Repositório

A estrutura atual do projeto no GitHub está organizada da seguinte maneira:

```text
Smart-Chair/
│
├── app/
│   └── Aplicativo Flutter e Dashboard
│
├── codigosESP/
│   └── Smart-Chair---ESP32-main/
│       └── Código ESP32 + MPU6050
│
├── controleMotores/
│   └── Código de controle dos motores
│
├── pi/
│   └── Servidor Raspberry Pi simulado
│       └── Utilizado para testes de comunicação
│
├── .gitignore
│
├── README.md
│
└── protocolo.md
```

**Observação:** a pasta `pi/` contém uma implementação de servidor simulado, utilizada para testes. Ela não representa o código principal de controle da cadeira em funcionamento físico.

---

## 🛠️ Tecnologias e Componentes

| Tecnologia / Componente | Aplicação |
|---|---|
| Raspberry Pi | Processamento e controle central |
| ESP32 | Leitura e interpretação dos gestos |
| MPU6050 | Sensor de aceleração e giroscópio |
| Python | Desenvolvimento dos módulos na Raspberry Pi |
| C/C++ | Programação do ESP32 |
| Flutter | Aplicativo e dashboard |
| Dart | Desenvolvimento mobile |
| WebSocket | Comunicação bidirecional |
| JSON | Formato das mensagens |
| PWM | Controle dos motores |
| Driver de motores | Acionamento dos motores |

---

## ⚙️ Execução do Projeto

### ESP32 + MPU6050

1. Acesse `codigosESP/Smart-Chair---ESP32-main/`.
2. Abra o projeto na IDE utilizada para programação do ESP32.
3. Configure as bibliotecas e conexões do MPU6050.
4. Configure os parâmetros de inclinação utilizados para reconhecimento dos gestos.
5. Compile e envie o código para o ESP32.

### Raspberry Pi — Controle dos Motores

1. Acesse `controleMotores/`.
2. Configure as conexões dos motores, sensores e LEDs.
3. Instale as dependências necessárias.
4. Configure os parâmetros de comunicação com os demais dispositivos.
5. Execute o código responsável pelo controle da cadeira.

### Aplicativo Flutter

1. Acesse a pasta `app/`.
2. Instale o Flutter SDK.
3. Execute:

```bash
flutter pub get
```

4. Configure o endereço IP da Raspberry Pi e os parâmetros de conexão WebSocket.
5. Execute o aplicativo:

```bash
flutter run
```

### Servidor Simulado

A pasta `pi/` contém uma implementação de servidor simulado para testes da comunicação com o aplicativo, permitindo validar o envio e recebimento de mensagens sem depender inicialmente da cadeira física.

---

## 📊 Diagrama de Sequência

<!-- Adicione o diagrama na pasta images/ -->

<div align="center">
  <img src="images/diagrama-sequencia.png" alt="Diagrama de sequência da Smart Chair" width="900">
  <p><em>Comunicação entre usuário, ESP32, Raspberry Pi, motores e aplicativo Flutter.</em></p>
</div>

---

## 🎯 Objetivo do Projeto

Desenvolver uma solução de mobilidade motorizada com controle intuitivo por gestos, integrando sistemas embarcados, sensores inerciais, processamento de dados, acionamento de motores e desenvolvimento mobile.

O projeto busca oferecer uma arquitetura integrada na qual o usuário possa controlar a cadeira por meio de movimentos gestuais ou comandos enviados diretamente pelo aplicativo, enquanto acompanha informações de funcionamento e segurança em tempo real.

---

## ⚠️ Segurança

Este projeto é um protótipo de desenvolvimento. Antes de qualquer utilização com pessoas, é indispensável realizar testes físicos controlados, validar os mecanismos de parada, verificar o comportamento em falhas de comunicação e implementar proteções independentes para o acionamento dos motores.

---

## 👨‍💻 Desenvolvimento

Projeto desenvolvido com foco em robótica, sistemas embarcados, sensores inerciais, comunicação entre dispositivos, controle de motores e desenvolvimento mobile.

