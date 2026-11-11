import 'dart:async';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';
import '../../control/presentation/control_controller.dart';
import '../../dashboard/domain/chair_repository.dart';
import '../../dashboard/presentation/dashboard_controller.dart';
import '../domain/voice_command.dart';
import '../../dashboard/domain/chair_status.dart';

class VoiceState {
  final bool listening;
  final String transcript;
  final String reply;
  final String? error;
  final bool speakReplies;

  const VoiceState({
    this.listening = false,
    this.transcript = '',
    this.reply = '',
    this.error,
    this.speakReplies = true,
  });

  VoiceState copyWith({
    bool? listening,
    String? transcript,
    String? reply,
    String? error,
    bool clearError = false,
    bool? speakReplies,
  }) =>
      VoiceState(
        listening: listening ?? this.listening,
        transcript: transcript ?? this.transcript,
        reply: reply ?? this.reply,
        error: clearError ? null : (error ?? this.error),
        speakReplies: speakReplies ?? this.speakReplies,
      );
}

class VoiceController extends Notifier<VoiceState> {
  /// Quanto tempo a cadeira anda após um comando de voz.
  static const moveDuration = Duration(seconds: 2);

  final SpeechToText _stt = SpeechToText();
  final FlutterTts _tts = FlutterTts();
  Timer? _autoStop;
  bool _moving = false;
  bool _sttReady = false;
  bool _ttsReady = false;
  bool _handled = false;
  String? _localeId;

  @override
  VoiceState build() => const VoiceState();

  /// Chamado ao abrir a tela.
  void reset() => state = VoiceState(speakReplies: state.speakReplies);

  /// Chamado ao sair da tela. Não altera o estado (pode rodar durante o dispose).
  void shutdown() {
    _autoStop?.cancel();
    _autoStop = null;
    _stt.cancel().catchError((_) {});
    _tts.stop();
    if (_moving) {
      _moving = false;
      Future.microtask(() => ref.read(controlControllerProvider.notifier).stop());
    }
  }

  void setSpeakReplies(bool v) {
    state = state.copyWith(speakReplies: v);
    if (!v) _tts.stop();
  }

  // ---------- Reconhecimento ----------

  Future<bool> _ensureSpeech() async {
    if (_sttReady) return true;
    _sttReady = await _stt.initialize(
      onStatus: (s) {
        if ((s == 'done' || s == 'notListening') && state.listening) {
          state = state.copyWith(listening: false);
        }
      },
      onError: (e) {
        state = state.copyWith(listening: false, error: _friendlyError(e.errorMsg));
      },
    );
    if (_sttReady) {
      final locales = await _stt.locales();
      for (final l in locales) {
        if (l.localeId.toLowerCase().replaceAll('-', '_') == 'pt_br') {
          _localeId = l.localeId;
          break;
        }
      }
    }
    return _sttReady;
  }

  String _friendlyError(String msg) {
    if (msg.contains('no_match') || msg.contains('timeout')) {
      return 'Não consegui ouvir. Toque no microfone e tente de novo.';
    }
    if (msg.contains('permission')) {
      return 'Permissão do microfone negada.';
    }
    return 'Erro no reconhecimento de voz ($msg).';
  }

  Future<void> toggleListening() =>
      state.listening ? stopListening() : startListening();

  Future<void> startListening() async {
    if (!await _ensureSpeech()) {
      state = state.copyWith(
        error: 'Reconhecimento de voz indisponível neste dispositivo ou navegador.',
      );
      return;
    }
    await _tts.stop();
    _handled = false;
    state = state.copyWith(listening: true, transcript: '', clearError: true);

    await _stt.listen(
      localeId: _localeId,
      listenFor: const Duration(seconds: 15),
      pauseFor: const Duration(seconds: 3),
      onResult: (r) {
        state = state.copyWith(transcript: r.recognizedWords);
        if (r.finalResult && !_handled) {
          _handled = true;
          state = state.copyWith(listening: false);
          handleText(r.recognizedWords);
        }
      },
    );
  }

  Future<void> stopListening() async {
    await _stt.stop();
    state = state.copyWith(listening: false);
  }

  // ---------- Execução dos comandos ----------

  /// Interpreta e executa um texto (falado ou vindo de uma sugestão).
  void handleText(String text) {
    if (text.trim().isEmpty) return;
    final reply = _execute(VoiceParser.parse(text));
    state = state.copyWith(transcript: text, reply: reply, clearError: true);
    _speak(reply);
  }

  /// Botão PARAR da tela de voz.
  void stopNow() {
    _stt.cancel().catchError((_) {});
    _stopMovement();
    state = state.copyWith(listening: false, reply: 'Parando.', clearError: true);
    _speak('Parando.');
  }

  String _execute(VoiceIntent intent) {
    final status = ref.read(chairStatusProvider).value;
    final online = status != null && status.isOnline;

    switch (intent) {
      case VoiceIntent.parar:
        _stopMovement();
        return 'Parando.';

      case VoiceIntent.bateria:
        if (!online) return 'A cadeira está offline.';
        return 'A bateria está em ${status.batteryPercent} por cento.';

      case VoiceIntent.status:
        if (!online) return 'A cadeira está offline.';
        final active = status.sensors.where((s) => s.active).length;
        final mode = status.mode.label.replaceAll(RegExp(r'[()]'), '');
        final obstacle =
            status.obstacleDetected ? 'Obstáculo detectado.' : 'Sem obstáculos.';
        return 'Estado ${status.state.name}. Modo $mode. $obstacle '
            '$active de ${status.sensors.length} sensores ativos.';

      case VoiceIntent.frente:
        return _move(ChairCommand.frente, 'frente', online);
      case VoiceIntent.tras:
        return _move(ChairCommand.tras, 'trás', online);
      case VoiceIntent.esquerda:
        return _move(ChairCommand.esquerda, 'a esquerda', online);
      case VoiceIntent.direita:
        return _move(ChairCommand.direita, 'a direita', online);

      case VoiceIntent.desconhecido:
        return 'Não entendi. Tente: "vá para frente", "pare" ou '
            '"qual é o nível da bateria?".';
    }
  }

  String _move(ChairCommand cmd, String label, bool online) {
    if (!online) return 'A cadeira está offline. Não enviei o comando.';
    _autoStop?.cancel();
    ref.read(controlControllerProvider.notifier).send(cmd);
    _moving = true;
    _autoStop = Timer(moveDuration, _stopMovement);
    return 'Indo para $label por ${moveDuration.inSeconds} segundos. '
        'Diga "pare" para interromper.';
  }

  void _stopMovement() {
    _autoStop?.cancel();
    _autoStop = null;
    _moving = false;
    ref.read(controlControllerProvider.notifier).stop();
  }

  // ---------- Resposta falada ----------

  Future<void> _speak(String text) async {
    if (!state.speakReplies) return;
    try {
      if (!_ttsReady) {
        await _tts.setLanguage('pt-BR');
        _ttsReady = true;
      }
      await _tts.speak(text);
    } catch (_) {
      // sem voz de saída: a resposta continua visível na tela
    }
  }
}

final voiceControllerProvider =
    NotifierProvider<VoiceController, VoiceState>(VoiceController.new);