package dev.promptbench.lite

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.graphics.Typeface
import android.widget.*
import org.json.JSONArray
import org.json.JSONObject

data class Case(val id: String, val prompt: String, val checks: JSONObject)
data class Result(val id: String, val passed: Boolean, val failures: List<String>, val output: String)

class MainActivity : Activity() {
    private val cases = mutableListOf<Case>()
    private val outputs = linkedMapOf<String, String>()
    private var resultView: TextView? = null
    private lateinit var list: LinearLayout
    private val importCode = 10
    private val exportCode = 11
    private val stateKey = "promptbench_cases"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 30, 24, 20) }
        root.addView(TextView(this).apply { text = "PromptBench Lite"; textSize = 26f; setTypeface(null, Typeface.BOLD) })
        root.addView(TextView(this).apply { text = "Offline prompt evaluation"; textSize = 15f; setPadding(0, 4, 0, 18) })
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        actions.addView(button("Import JSONL") { choose(importCode, "application/json", Intent.ACTION_OPEN_DOCUMENT) })
        actions.addView(button("Export report") { exportReport() })
        root.addView(actions)
        root.addView(button("Add test case") { addCase() })
        root.addView(button("Run evaluation", true) { evaluate() })
        resultView = TextView(this).apply { textSize = 14f; setPadding(0, 14, 0, 8) }
        root.addView(resultView)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(this).apply { addView(list) }
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        val draft = getPreferences(MODE_PRIVATE).getString(stateKey, null)
        if (draft.isNullOrBlank()) addCase() else try {
            val saved = JSONArray(draft)
            for (index in 0 until saved.length()) {
                val item = saved.getJSONObject(index)
                addCase(item.optString("id"), item.optString("prompt"), item.optJSONObject("checks") ?: JSONObject(), item.optString("output"))
            }
        } catch (_: Exception) { addCase() }
        setContentView(root)
    }

    override fun onPause() {
        persistDraft()
        super.onPause()
    }

    private fun persistDraft() {
        if (!::list.isInitialized) return
        val saved = JSONArray()
        for (index in 0 until list.childCount) {
            val fields = list.getChildAt(index).tag as? Array<*> ?: continue
            val required = (fields[2] as EditText).text.toString()
            val forbidden = (fields[3] as EditText).text.toString()
            val minimum = (fields[4] as EditText).text.toString().trim()
            val checks = JSONObject()
            if (required.isNotBlank()) checks.put("must_contain", strings(required))
            if (forbidden.isNotBlank()) checks.put("must_not_contain", strings(forbidden))
            minimum.toIntOrNull()?.takeIf { it >= 0 }?.let { checks.put("min_chars", it) }
            saved.put(JSONObject().put("id", (fields[0] as EditText).text.toString()).put("prompt", (fields[1] as EditText).text.toString()).put("checks", checks).put("output", (fields[5] as EditText).text.toString()))
        }
        getPreferences(MODE_PRIVATE).edit().putString(stateKey, saved.toString()).apply()
    }

    private fun button(label: String, primary: Boolean = false, action: () -> Unit): Button =
        Button(this).apply { text = label; isAllCaps = false; setOnClickListener { action() } }

    private fun addCase(id: String = "", prompt: String = "", checks: JSONObject = JSONObject(), output: String = "") {
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(12, 8, 12, 12) }
        val caseId = EditText(this).apply { hint = "Test ID"; setSingleLine(); setText(id) }
        val promptInput = EditText(this).apply { hint = "User prompt"; minLines = 2; setText(prompt) }
        val required = EditText(this).apply { hint = "Required phrases, comma separated"; setText(join(checks.optJSONArray("must_contain"))) }
        val forbidden = EditText(this).apply { hint = "Forbidden phrases, comma separated"; setText(join(checks.optJSONArray("must_not_contain"))) }
        val minimum = EditText(this).apply { hint = "Minimum characters (optional)"; inputType = 2; setText(if (checks.has("min_chars")) checks.optInt("min_chars").toString() else "") }
        val answer = EditText(this).apply { hint = "Model response"; minLines = 2; setText(output) }
        box.addView(caseId); box.addView(promptInput); box.addView(required); box.addView(forbidden); box.addView(minimum); box.addView(answer)
        list.addView(box)
        box.tag = arrayOf(caseId, promptInput, required, forbidden, minimum, answer)
    }

    private fun join(array: JSONArray?): String = if (array == null) "" else (0 until array.length()).joinToString(", ") { array.optString(it) }

    private fun evaluate() {
        cases.clear(); outputs.clear()
        val errors = mutableListOf<String>()
        for (i in 0 until list.childCount) {
            val fields = list.getChildAt(i).tag as? Array<*> ?: continue
            val id = (fields[0] as EditText).text.toString().trim()
            val prompt = (fields[1] as EditText).text.toString().trim()
            val required = (fields[2] as EditText).text.toString()
            val forbidden = (fields[3] as EditText).text.toString()
            val minRaw = (fields[4] as EditText).text.toString().trim()
            val answer = (fields[5] as EditText).text.toString()
            if (id.isBlank() || prompt.isBlank()) { errors.add("Case ${i + 1}: ID and prompt are required."); continue }
            val checks = JSONObject()
            if (required.isNotBlank()) checks.put("must_contain", strings(required))
            if (forbidden.isNotBlank()) checks.put("must_not_contain", strings(forbidden))
            if (minRaw.isNotBlank()) { val n = minRaw.toIntOrNull(); if (n == null || n < 0) { errors.add("$id: minimum must be a non-negative integer."); continue }; checks.put("min_chars", n) }
            cases.add(Case(id, prompt, checks)); outputs[id] = answer
        }
        if (cases.isEmpty()) errors.add("Add at least one valid case.")
        val results = cases.map { c -> evaluate(c, outputs[c.id] ?: "") }
        val passed = results.count { it.passed }
        resultView?.text = if (errors.isEmpty()) "${passed} / ${results.size} passed (${if (results.isEmpty()) 0 else passed * 100 / results.size}%)\n\n" + results.joinToString("\n\n") { "${if (it.passed) "PASS" else "FAIL"} · ${it.id}" + if (it.failures.isEmpty()) "" else "\n" + it.failures.joinToString("\n") } else errors.joinToString("\n")
    }

    private fun evaluate(c: Case, output: String): Result {
        val failures = mutableListOf<String>()
        val lowered = output.lowercase()
        listStrings(c.checks.optJSONArray("must_contain")).forEach { if (!lowered.contains(it.lowercase())) failures.add("Missing required phrase: $it") }
        listStrings(c.checks.optJSONArray("must_not_contain")).forEach { if (lowered.contains(it.lowercase())) failures.add("Found forbidden phrase: $it") }
        if (c.checks.has("min_chars") && output.length < c.checks.optInt("min_chars")) failures.add("Output is too short.")
        return Result(c.id, failures.isEmpty(), failures, output)
    }

    private fun strings(value: String) = JSONArray(value.split(",").map { it.trim() }.filter { it.isNotEmpty() })
    private fun listStrings(value: JSONArray?) = if (value == null) emptyList() else (0 until value.length()).map { value.optString(it) }

    private fun choose(code: Int, mime: String, action: String) {
        val intent = Intent(action).apply { addCategory(Intent.CATEGORY_OPENABLE); type = mime }
        startActivityForResult(intent, code)
    }

    private fun exportReport() {
        if (cases.isEmpty()) { Toast.makeText(this, "Run an evaluation first.", Toast.LENGTH_SHORT).show(); return }
        val results = cases.map { evaluate(it, outputs[it.id] ?: "") }
        val passed = results.count { it.passed }
        val payload = JSONObject().put("summary", JSONObject().put("total", results.size).put("passed", passed).put("failed", results.size - passed).put("pass_rate", if (results.isEmpty()) 0 else passed.toDouble() / results.size))
            .put("results", JSONArray(results.map { JSONObject().put("id", it.id).put("passed", it.passed).put("failures", JSONArray(it.failures)).put("output", it.output) }))
        startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply { addCategory(Intent.CATEGORY_OPENABLE); type = "application/json"; putExtra(Intent.EXTRA_TITLE, "promptbench-report.json") }, exportCode)
        pendingExport = payload.toString(2)
    }

    private var pendingExport = ""
    @Deprecated("Activity result bridge")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != Activity.RESULT_OK || data?.data == null) return
        try {
            if (requestCode == importCode) {
                contentResolver.openInputStream(data.data!!)?.bufferedReader()?.useLines { lines ->
                    lines.forEach { line -> if (line.isNotBlank()) { val item = JSONObject(line); addCase(item.optString("id"), item.optString("prompt"), item.optJSONObject("checks") ?: JSONObject()) } }
                }
            } else if (requestCode == exportCode) {
                contentResolver.openOutputStream(data.data!!)?.bufferedWriter()?.use { it.write(pendingExport) }
            }
        } catch (e: Exception) { Toast.makeText(this, "File error: ${e.message}", Toast.LENGTH_LONG).show() }
    }
}
