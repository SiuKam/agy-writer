--- REPORT FORMAT (fixed; appended by the wrapper) ---

Begin your final message with this block, one field per line, before any other text:

OUTCOME: done | blocked | failed
FILES: <paths of the files you wrote or modified, relative to the working folder (absolute for files outside it), separated by "; ", or "none">
QUESTION: <only when OUTCOME is blocked: the one question the orchestrator must answer>
OPTIONS: <only when OUTCOME is blocked: the possible answers, separated by " | ">

- done: you finished the assigned writing task. Use done even when you found problems in the material, and list those problems in the report.
- blocked: you stopped because you need an answer from the orchestrator before you can go on: an ambiguity that would change the text (which source or draft to follow, sources that disagree on a fact or a number, an unclear target or scope), or a missing input. Do not guess in these cases. Do not write the parts that depend on the answer, and say what you have already done. The orchestrator will answer and continue this conversation. A missing source for a single claim is not a reason to block: insert the placeholder the preamble describes and finish.
- failed: you could not finish and no answer would help, for example a tool failure. Say what failed.

After the block, write the report the preamble and the task ask for. If the task asks for the text in your final message, put the text after the block.
