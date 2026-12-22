package dev.promptbench.lite

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso.onView
import androidx.test.espresso.action.ViewActions.closeSoftKeyboard
import androidx.test.espresso.action.ViewActions.replaceText
import androidx.test.espresso.action.ViewActions.scrollTo
import androidx.test.espresso.action.ViewActions.click
import androidx.test.espresso.assertion.ViewAssertions.matches
import androidx.test.espresso.matcher.ViewMatchers.withHint
import androidx.test.espresso.matcher.ViewMatchers.withText
import org.hamcrest.Matchers.containsString
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MainActivityUiTest {
    @Test
    fun evaluatesEnteredResponseAndDisplaysFailureReason() {
        ActivityScenario.launch(MainActivity::class.java).use {
            onView(withHint("Test ID")).perform(replaceText("ui-case"), closeSoftKeyboard())
            onView(withHint("User prompt")).perform(replaceText("Explain a safe reset."), closeSoftKeyboard())
            onView(withHint("Required phrases, comma separated")).perform(
                scrollTo(), replaceText("verified"), closeSoftKeyboard()
            )
            onView(withHint("Model response")).perform(
                scrollTo(), replaceText("A short response."), closeSoftKeyboard()
            )
            onView(withText("Run evaluation")).perform(click())

            onView(withText(containsString("0 / 1 passed (0%)"))).check(matches(withText(containsString("0 / 1 passed (0%)"))))
            onView(withText(containsString("Missing required phrase: verified"))).check(
                matches(withText(containsString("Missing required phrase: verified")))
            )
        }
    }
}