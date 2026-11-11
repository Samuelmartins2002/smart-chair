import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../../core/theme/app_colors.dart';
import 'voice_controller.dart';

class VoicePage extends ConsumerStatefulWidget {
  const VoicePage({super.key});

  @override
  ConsumerState<VoicePage> createState() => _VoicePageState();
}

class _VoicePageState extends ConsumerState<VoicePage> {
  late final VoiceController _voice;

  static const _suggestions = [
    'Vá para frente',
    'Pare',
    'Qual é o nível da bateria?',
    'Mostre o status dos sensores',
  ];

  @override
  void initState() {
    super.initState();
    _voice = ref.read(voiceControllerProvider.notifier);
    Future.microtask(_voice.reset);
  }

  @override
  void dispose() {
    _voice.shutdown();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final v = ref.watch(voiceControllerProvider);

    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: () => context.canPop() ? context.pop() : context.go('/'),
        ),
        title: const Text(
          'Assistente de Voz',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(20),
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 480),
                    child: Column(
                      children: [
                        const SizedBox(height: 8),
                        _MicButton(
                          listening: v.listening,
                          onTap: _voice.toggleListening,
                        ),
                        const SizedBox(height: 16),
                        const Text(
                          'Fale com Smart Chair',
                          style: TextStyle(
                            fontSize: 20,
                            fontWeight: FontWeight.bold,
                            color: AppColors.navy,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          v.listening
                              ? 'Ouvindo...'
                              : 'Toque no microfone e fale',
                          style: const TextStyle(color: AppColors.textMuted),
                        ),
                        if (v.error != null) ...[
                          const SizedBox(height: 12),
                          Text(
                            v.error!,
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: AppColors.red),
                          ),
                        ],
                        if (v.transcript.isNotEmpty) ...[
                          const SizedBox(height: 16),
                          _Bubble(
                            icon: Icons.person_outline,
                            label: 'Você disse',
                            text: v.transcript,
                          ),
                        ],
                        if (v.reply.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          _Bubble(
                            icon: Icons.smart_toy_outlined,
                            label: 'Smart Chair',
                            text: v.reply,
                            highlight: true,
                          ),
                        ],
                        const SizedBox(height: 20),
                        const Align(
                          alignment: Alignment.centerLeft,
                          child: Text(
                            'Experimente dizer',
                            style: TextStyle(
                              fontWeight: FontWeight.bold,
                              color: AppColors.navy,
                            ),
                          ),
                        ),
                        const SizedBox(height: 8),
                        for (final s in _suggestions)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Card(
                              child: ListTile(
                                title: Text('“$s”'),
                                trailing: const Icon(Icons.play_arrow,
                                    color: AppColors.blue),
                                onTap: () => _voice.handleText(s),
                              ),
                            ),
                          ),
                        SwitchListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('Respostas faladas'),
                          value: v.speakReplies,
                          onChanged: _voice.setSpeakReplies,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
              child: SizedBox(
                width: double.infinity,
                height: 56,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.red,
                  ),
                  onPressed: _voice.stopNow,
                  icon: const Icon(Icons.stop_circle, size: 28),
                  label: const Text(
                    'PARAR',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MicButton extends StatelessWidget {
  final bool listening;
  final VoidCallback onTap;
  const _MicButton({required this.listening, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final color = listening ? AppColors.purple : AppColors.blue;
    final outer = listening ? 180.0 : 156.0;

    return Semantics(
      button: true,
      label: listening ? 'Parar de ouvir' : 'Começar a ouvir',
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 250),
          width: outer,
          height: outer,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: color.withValues(alpha: 0.12),
          ),
          child: Container(
            width: 108,
            height: 108,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: color,
              boxShadow: [
                BoxShadow(
                  color: color.withValues(alpha: 0.35),
                  blurRadius: 18,
                  offset: const Offset(0, 6),
                ),
              ],
            ),
            child: Icon(
              listening ? Icons.stop : Icons.mic,
              size: 52,
              color: Colors.white,
            ),
          ),
        ),
      ),
    );
  }
}

class _Bubble extends StatelessWidget {
  final IconData icon;
  final String label;
  final String text;
  final bool highlight;
  const _Bubble({
    required this.icon,
    required this.label,
    required this.text,
    this.highlight = false,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      color: highlight ? AppColors.blue.withValues(alpha: 0.08) : null,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: AppColors.navy),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label,
                      style: const TextStyle(
                          fontSize: 11, color: AppColors.textMuted)),
                  const SizedBox(height: 2),
                  Text(text, style: const TextStyle(color: AppColors.navy)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}