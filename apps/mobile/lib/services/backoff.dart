/// Retry / backoff policy for the offline sync engine (§47).
///
/// See `docs/offline-sync.md` §5.3.
library;

import 'dart:math';

/// How a failure should be handled by the queue.
enum RetryVerdict {
  /// Transient — schedule another attempt after a backoff delay.
  retry,

  /// Offline — hold the operation but do NOT consume an attempt. Three days in
  /// the field must never exhaust the retry budget.
  hold,

  /// Version divergence — route to the conflict store, never retry blindly.
  conflict,

  /// Token expired — refresh once, then requeue.
  reauth,

  /// Permanent (validation, RBAC, payload too large). Retrying cannot help.
  fatal,
}

/// Exponential backoff with full jitter.
///
/// `delay(n) = min(base * 2^n, max) * random(0.5..1.0)`
///
/// Full jitter prevents a fleet of queued operations from stampeding the API
/// the instant a hotspot comes back up.
class BackoffPolicy {
  const BackoffPolicy({
    this.base = const Duration(seconds: 2),
    this.max = const Duration(minutes: 15),
    this.maxAttempts = 8,
    this.jitterFloor = 0.5,
  });

  final Duration base;
  final Duration max;
  final int maxAttempts;

  /// Lower bound of the jitter multiplier; upper bound is always 1.0.
  final double jitterFloor;

  static final Random _random = Random();

  /// Nominal (un-jittered) delay before attempt number [attempt].
  ///
  /// [attempt] is the number of failures so far: 0 → `base`, 1 → `2*base`, …
  Duration nominalDelay(int attempt) {
    final n = attempt < 0 ? 0 : attempt;

    // Cap the exponent before shifting so we never overflow on a wild value.
    if (n >= 30) return max;

    final micros = base.inMicroseconds * (1 << n);
    if (micros >= max.inMicroseconds) return max;
    return Duration(microseconds: micros);
  }

  /// Jittered delay actually used by the scheduler.
  Duration delayFor(int attempt, {Random? random}) {
    final rng = random ?? _random;
    final nominal = nominalDelay(attempt).inMicroseconds;
    final factor = jitterFloor + rng.nextDouble() * (1.0 - jitterFloor);
    return Duration(microseconds: (nominal * factor).round());
  }

  /// Wall-clock moment the operation becomes eligible again.
  DateTime nextAttemptAt(int attempt, {DateTime? now, Random? random}) =>
      (now ?? DateTime.now().toUtc()).add(delayFor(attempt, random: random));

  bool isExhausted(int attempts) => attempts >= maxAttempts;

  /// Classify a transport failure.
  ///
  /// [statusCode] is null for a socket-level failure (no response at all).
  RetryVerdict classify({int? statusCode, bool offline = false}) {
    if (offline) return RetryVerdict.hold;

    // No HTTP response: unreachable host, DNS failure, socket timeout.
    if (statusCode == null) return RetryVerdict.hold;

    if (statusCode == 401) return RetryVerdict.reauth;
    if (statusCode == 409) return RetryVerdict.conflict;

    // Explicitly retryable server / throttling signals.
    const retryable = <int>{408, 425, 429, 500, 502, 503, 504};
    if (retryable.contains(statusCode)) return RetryVerdict.retry;

    // 4xx other than the above is a client-side defect — the payload is wrong
    // and resending it unchanged will fail identically.
    if (statusCode >= 400 && statusCode < 500) return RetryVerdict.fatal;

    if (statusCode >= 500) return RetryVerdict.retry;

    return RetryVerdict.fatal;
  }

  /// Honour a `Retry-After` header when the server supplies one, otherwise fall
  /// back to the jittered exponential delay.
  Duration delayFromHeader(String? retryAfter, int attempt, {Random? random}) {
    if (retryAfter != null) {
      final seconds = int.tryParse(retryAfter.trim());
      if (seconds != null && seconds >= 0) {
        final d = Duration(seconds: seconds);
        return d > max ? max : d;
      }
      final at = DateTime.tryParse(retryAfter.trim());
      if (at != null) {
        final d = at.toUtc().difference(DateTime.now().toUtc());
        if (d > Duration.zero) return d > max ? max : d;
      }
    }
    return delayFor(attempt, random: random);
  }
}
