// BuktiBrief as a Future AGI Omega agent (Track 01: Best agent for a real job).
//
// The agent is defined and run through Omega (@future-agi/omega-core):
// runAgent drives the loop, the model must call the research_brief tool,
// Omega validates the tool call against its schema before execute runs,
// and the tool result comes back through the runtime.
//
// Model routing, honest by construction:
// - OMEGA_MODEL=vendor:model set  -> real vendor model via Omega providers
//   (that vendor's key env var is required; billed to that account).
// - OMEGA_MODEL unset (default, Rp0) -> Omega's scriptedModel: a
//   deterministic router that calls research_brief with the user's question
//   and then reports the tool's verified counts verbatim. It does not
//   think and is labelled as scripted in the output. All research,
//   verification and gating happen inside the tool either way.
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { agent, runAgent, tool } from "@future-agi/omega-core";
import { scriptedModel } from "@future-agi/omega-core/testing";

const execFileAsync = promisify(execFile);
const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export const researchBrief = tool({
  name: "research_brief",
  description:
    "Research a topic and check every source. Returns a brief whose claims " +
    "are each bound to a quoted source span and independently verified; " +
    "unsupported claims are caught, false premises flagged, and export " +
    "stays blocked until a human approves.",
  inputSchema: {
    type: "object",
    properties: {
      question: { type: "string", description: "The research question" },
      resume_run_id: {
        type: "string",
        description: "Optional: resume a checkpointed run stopped halfway",
      },
    },
    required: ["question"],
  },
  async execute({ question, resume_run_id }) {
    const args = resume_run_id
      ? ["-m", "app.cli", "--resume", resume_run_id, "--json"]
      : ["-m", "app.cli", question, "--json"];
    const { stdout } = await execFileAsync("python3", args, {
      cwd: projectRoot,
      timeout: 180_000,
      maxBuffer: 4 * 1024 * 1024,
    });
    const brief = JSON.parse(stdout.slice(stdout.indexOf("{")));
    return {
      run_id: brief.run_id,
      stage: brief.stage,
      resumed: brief.resumed,
      premise_status: brief.premise.status,
      premise_reason: brief.premise.reason,
      counts: brief.counts,
      supported_claims: brief.claims
        .filter((c) => c.verdict?.status === "supported")
        .map((c) => ({ text: c.text, span: c.span, url: c.url })),
      caught_claims: brief.claims
        .filter((c) => c.verdict?.status !== "supported")
        .map((c) => ({ text: c.text, verdict: c.verdict?.status,
                        reason: c.verdict?.reason })),
      export_gate: "blocked until a human approves the run",
    };
  },
});

function scriptedRouter(question) {
  return scriptedModel({
    id: "buktibrief-scripted",
    turns: [
      {
        content: "",
        toolCalls: [{
          id: "call-1",
          name: "research_brief",
          arguments: { question },
        }],
      },
      (request) => {
        const toolMsg = [...request.messages].reverse()
          .find((m) => m.role === "tool");
        const raw = typeof toolMsg?.content === "string"
          ? toolMsg.content : JSON.stringify(toolMsg?.content ?? {});
        let r;
        try { r = JSON.parse(raw); } catch { r = null; }
        if (!r || !r.counts) return `Tool result: ${raw.slice(0, 1000)}`;
        const lines = [
          `[Omega scripted router — no LLM key; research + verification ran in the tool]`,
          `Premise: ${r.premise_status} — ${r.premise_reason}`,
          `Claims: ${r.counts.supported}/${r.counts.total} supported, ` +
            `${r.counts.caught} caught by the verifier.`,
          ...r.supported_claims.map(
            (c, i) => `${i + 1}. ${c.text}\n   > "${c.span}" (${c.url})`),
          `Export gate: ${r.export_gate} (run ${r.run_id}).`,
        ];
        return lines.join("\n");
      },
    ],
  });
}

export async function runBuktiBrief(question) {
  const vendorModel = process.env.OMEGA_MODEL;
  const model = vendorModel ? null : scriptedRouter(question);
  const spec = agent({
    name: "BuktiBrief",
    instructions:
      "You are a research agent for a real job: research a topic and check " +
      "every source. Always call research_brief before answering. Report " +
      "only claims the tool verified as supported, quote their spans, flag " +
      "unverified premises, and never invent citations.",
    model: vendorModel ?? model.id,
    tools: [researchBrief],
  });
  const result = await runAgent(spec, question,
    model ? { providers: [model] } : {});
  return result;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const question = process.argv.slice(2).join(" ") ||
    "What is the capital of Indonesia?";
  const result = await runBuktiBrief(question);
  console.log(result.content);
  console.log(`\n[omega] toolResults=${result.toolResults?.length ?? 0} ` +
    `model=${process.env.OMEGA_MODEL ?? "buktibrief-scripted (no key)"}`);
}
