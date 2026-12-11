# 🦽 Sistema de Controle de Cadeira de Rodas por Gestos

Sistema de controle de uma cadeira de rodas motorizada que utiliza reconhecimento de gestos por inclinação da mão, comunicação entre dispositivos embarcados e um aplicativo mobile para monitoramento e controle remoto.

O projeto integra um **ESP32 com sensor MPU6050**, uma **Raspberry Pi** e um aplicativo desenvolvido em **Flutter**, permitindo tanto o controle por gestos quanto o envio de comandos diretamente pelo dashboard.

---

## 📸 O Projeto

<!-- Adicione aqui uma imagem da cadeira de rodas -->
<div align="center">
  <img src="images/cadeira.jpg" alt="Cadeira de rodas motorizada desenvolvida no projeto" width="600">
  <p><em>Figura 1 – Protótipo da cadeira de rodas motorizada.</em></p>
</div>

---

## 🏗️ Arquitetura do Sistema

O sistema é dividido em três módulos principais:

### 1. ESP32 + MPU6050 — Reconhecimento de Gestos

Responsável pela leitura dos dados do sensor inercial MPU6050 e pela interpretação dos movimentos realizados pelo usuário.

Principais funcionalidades:
- Leitura dos dados de aceleração e giroscópio do MPU6050.
- Cálculo dos ângulos de inclinação (pitch e roll).
- Definição dos limites de inclinação para identificação dos gestos.
- Reconhecimento de comandos direcionais, como:
  - Frente;
  - Ré;
  - Esquerda;
  - Direita;
  - Parar.
- Envio dos comandos interpretados para a Raspberry Pi.

### 2. Raspberry Pi — Controle Central

Responsável pelo gerenciamento geral da cadeira e pela execução dos comandos recebidos.

Principais funcionalidades:
- Comunicação com o ESP32.
- Recebimento e interpretação dos comandos de movimento.
- Controle dos motores por meio de driver e sinais PWM.
- Gerenciamento dos sensores do sistema.
- Controle dos LEDs de sinalização e status.
- Comunicação bidirecional com o aplicativo Flutter.
- Envio de informações de funcionamento e estado do sistema para o dashboard.
- Recebimento de comandos enviados diretamente pelo aplicativo.

### 3. Flutter — Aplicativo e Dashboard

Interface mobile desenvolvida em Flutter para monitoramento e controle da cadeira de rodas.

Principais funcionalidades:
- Visualização do estado de funcionamento do sistema.
- Recebimento de informações enviadas pela Raspberry Pi.
- Exibição do gesto reconhecido e do movimento executado.
- Envio de comandos manuais para a cadeira.
- Interface de controle direcional.
- Monitoramento das informações dos sensores e dos estados dos dispositivos.

---

## 🔄 Fluxo de Comunicação

O sistema utiliza comunicação bidirecional entre os dispositivos, com um processo inicial de identificação e confirmação de conexão (*handshake*).

**Inicialização e pareamento:**

Tanto o ESP32 quanto o aplicativo Flutter realizam o processo de handshake com a Raspberry Pi antes de iniciar o envio de comandos.

Processo de comunicação:
1. `hello_ok [SYN]`
2. `hello_ok [SYN+ACK]`
3. `ack [ACK]`

Após a confirmação da comunicação, os dispositivos ficam habilitados para trocar informações e comandos.

**Controle por gestos:**

1. O usuário realiza um movimento com a mão.
2. O MPU6050 identifica a inclinação.
3. O ESP32 interpreta os ângulos e identifica o gesto.
4. A Raspberry Pi recebe o comando.
5. A Raspberry Pi decide a ação e aciona os motores por PWM.
6. O estado da execução é enviado ao aplicativo Flutter.
7. O dashboard é atualizado com as informações do movimento.

**Controle pelo aplicativo:**

1. O usuário seleciona um comando no dashboard.
2. O Flutter envia o comando para a Raspberry Pi.
3. A Raspberry Pi interpreta a solicitação.
4. Os motores são acionados conforme o comando recebido.
5. O aplicativo recebe as informações de execução e atualiza o dashboard.

---

## 🗂️ Organização do Repositório

O projeto está dividido em três módulos principais:

```text
/
├── raspberry-pi/
│   ├── main.py
│   ├── motors/
│   ├── sensors/
│   ├── leds/
│   └── communication/
│
├── esp32-mpu6050/
│   ├── main/
│   ├── sensors/
│   └── gesture_recognition/
│
├── flutter-app/
│   ├── lib/
│   ├── assets/
│   ├── android/
│   └── pubspec.yaml
│
├── images/
│   └── cadeira.jpg
│
└── README.md
```

*Estrutura ilustrativa: os diretórios podem ser ajustados conforme a organização real dos códigos.*

---

## 🛠️ Tecnologias e Componentes

| Tecnologia / Componente | Aplicação |
|---|---|
| Raspberry Pi | Controle central do sistema |
| ESP32 | Processamento dos gestos |
| MPU6050 | Sensor inercial |
| Python | Desenvolvimento na Raspberry Pi |
| C/C++ | Programação do ESP32 |
| Flutter | Aplicativo e dashboard |
| Dart | Desenvolvimento do aplicativo |
| PWM | Controle de velocidade dos motores |
| Driver de motores | Acionamento dos motores |

---

## ⚙️ Instalação e Execução

### Raspberry Pi

1. Clone o repositório.
2. Acesse a pasta `raspberry-pi`.
3. Instale as dependências necessárias.
4. Configure as conexões dos motores, sensores e LEDs.
5. Execute o programa principal.

### ESP32 + MPU6050

1. Abra o projeto do ESP32 na IDE utilizada.
2. Instale as bibliotecas necessárias para o MPU6050.
3. Configure os parâmetros de comunicação.
4. Ajuste os limites de inclinação utilizados no reconhecimento dos gestos.
5. Compile e envie o código para o ESP32.

### Aplicativo Flutter

1. Instale o Flutter SDK.
2. Acesse a pasta `flutter-app`.
3. Execute `flutter pub get`.
4. Configure o endereço e os parâmetros de comunicação com a Raspberry Pi.
5. Execute `flutter run`.

---

## 📊 Diagrama de Sequência

<!-- Adicione aqui o diagrama de comunicação do sistema -->
<div align="center">
  <img src="images/diagrama-sequencia.png" alt="Diagrama de sequência do sistema" width="850">
  <p><em>Figura 2 – Comunicação entre usuário, ESP32, Raspberry Pi, motores e aplicativo Flutter.</em></p>
</div>

---

## 🎯 Objetivo do Projeto

Desenvolver uma solução de mobilidade motorizada com controle intuitivo por gestos, integrando sistemas embarcados, sensores inerciais, processamento de dados e uma interface mobile.

A arquitetura também permite o controle manual por meio do aplicativo Flutter, oferecendo duas formas de interação com a cadeira: **controle por gestos e controle pelo dashboard**.

---

## ⚠️ Segurança

Este projeto é um protótipo de desenvolvimento. Antes de qualquer utilização com pessoas, são necessários testes físicos, validação dos mecanismos de parada, tratamento de falhas de comunicação e implementação de proteções independentes para os motores.

---

## 👨‍💻 Desenvolvimento

Projeto desenvolvido com foco na integração de sistemas embarcados, robótica, sensores inerciais, comunicação entre dispositivos e desenvolvimento mobile.
