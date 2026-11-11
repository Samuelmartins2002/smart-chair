enum VoiceIntent {
  frente,
  tras,
  esquerda,
  direita,
  parar,
  bateria,
  status,
  desconhecido,
}

class VoiceParser {
  static const _accents = {
    'á': 'a', 'à': 'a', 'â': 'a', 'ã': 'a',
    'é': 'e', 'ê': 'e', 'í': 'i',
    'ó': 'o', 'ô': 'o', 'õ': 'o',
    'ú': 'u', 'ç': 'c',
  };

  static const _stopWords = {
    'pare', 'parar', 'stop', 'freie', 'freia', 'frear', 'emergencia', 'socorro',
  };

  /// minúsculas, sem acentos nem pontuação
  static String normalize(String s) {
    final b = StringBuffer();
    for (final ch in s.toLowerCase().split('')) {
      b.write(_accents[ch] ?? ch);
    }
    return b
        .toString()
        .replaceAll(RegExp(r'[^a-z0-9 ]'), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }

  static VoiceIntent parse(String text) {
    final t = normalize(text);
    if (t.isEmpty) return VoiceIntent.desconhecido;
    final words = t.split(' ').toSet();

    // 1) Parar vem sempre primeiro (segurança).
    //    "para" sozinho é parar; "para frente" NÃO é.
    if (words.any(_stopWords.contains) || t == 'para') return VoiceIntent.parar;

    // 2) Consultas
    if (words.contains('bateria') || words.contains('carga')) {
      return VoiceIntent.bateria;
    }
    if (words.any({'status', 'sensor', 'sensores', 'estado'}.contains)) {
      return VoiceIntent.status;
    }

    // 3) Direções
    if (words.any({'tras', 're', 'voltar', 'recuar'}.contains)) {
      return VoiceIntent.tras;
    }
    if (words.contains('esquerda')) return VoiceIntent.esquerda;
    if (words.contains('direita')) return VoiceIntent.direita;
    if (words.any({'frente', 'avancar', 'avance', 'siga'}.contains)) {
      return VoiceIntent.frente;
    }

    return VoiceIntent.desconhecido;
  }
}