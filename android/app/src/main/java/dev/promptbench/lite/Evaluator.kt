package dev.promptbench.lite

import java.util.Locale

data class EvaluationChecks(
    val requiredPhrases: List<String> = emptyList(),
    val forbiddenPhrases: List<String> = emptyList(),
    val minimumCharacters: Int? = null
)

data class EvaluationResult(val failures: List<String>) {
    val passed: Boolean get() = failures.isEmpty()
}

fun evaluateOutput(output: String, checks: EvaluationChecks): EvaluationResult {
    val normalizedOutput = output.lowercase(Locale.ROOT)
    val failures = mutableListOf<String>()
    checks.requiredPhrases.forEach { phrase ->
        if (!normalizedOutput.contains(phrase.lowercase(Locale.ROOT))) {
            failures.add("Missing required phrase: $phrase")
        }
    }
    checks.forbiddenPhrases.forEach { phrase ->
        if (normalizedOutput.contains(phrase.lowercase(Locale.ROOT))) {
            failures.add("Found forbidden phrase: $phrase")
        }
    }
    val characterCount = output.codePointCount(0, output.length)
    checks.minimumCharacters?.let { minimum ->
        if (characterCount < minimum) failures.add("Output is too short.")
    }
    return EvaluationResult(failures)
}
