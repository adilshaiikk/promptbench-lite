package dev.promptbench.lite

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class EvaluatorTest {
    @Test
    fun requiredPhraseCheckIsCaseInsensitive() {
        val result = evaluateOutput("The verified POLICY is here.", EvaluationChecks(requiredPhrases = listOf("policy")))
        assertTrue(result.passed)
    }

    @Test
    fun reportsMissingAndForbiddenPhrases() {
        val result = evaluateOutput(
            "Contains unsafe guidance.",
            EvaluationChecks(requiredPhrases = listOf("verified"), forbiddenPhrases = listOf("unsafe"))
        )
        assertEquals(
            listOf("Missing required phrase: verified", "Found forbidden phrase: unsafe"),
            result.failures
        )
    }

    @Test
    fun minimumCountsUnicodeCodePoints() {
        assertTrue(evaluateOutput("😀", EvaluationChecks(minimumCharacters = 1)).passed)
        assertEquals(
            listOf("Output is too short."),
            evaluateOutput("😀", EvaluationChecks(minimumCharacters = 2)).failures
        )
    }

    @Test
    fun emptyChecksPass() {
        assertTrue(evaluateOutput("", EvaluationChecks()).passed)
    }
}
