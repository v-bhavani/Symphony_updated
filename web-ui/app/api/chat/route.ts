import { NextRequest, NextResponse } from "next/server";
import OpenAI from "openai";
import { listTools, callTool } from "@/lib/mcp";
import { AZURE_COPILOT_SYSTEM_PROMPT } from "@/lib/system-prompt";

export const maxDuration = 60;

type ToolTrace = { name: string; arguments: Record<string, unknown>; result: string; isError?: boolean };

function mcpToolToOpenAI(t: { name: string; description: string; inputSchema: object }) {
  return {
    type: "function" as const,
    function: {
      name: t.name,
      description: t.description,
      parameters: t.inputSchema,
    },
  };
}

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const { prompt, apiKey, mcpServerUrl, dryRun } = body as {
      prompt: string;
      apiKey?: string;
      mcpServerUrl?: string;
      dryRun?: boolean;
    };
    const key = apiKey || process.env.OPENAI_API_KEY;
    const mcpBase = mcpServerUrl || process.env.MCP_SERVER_URL || process.env.NEXT_PUBLIC_MCP_SERVER_URL || "http://localhost:8000";
    if (!key) {
      return NextResponse.json({ error: "Missing OpenAI API key" }, { status: 400 });
    }
    if (!prompt?.trim()) {
      return NextResponse.json({ error: "Missing prompt" }, { status: 400 });
    }

    const openai = new OpenAI({ apiKey: key });
    const mcpTools = await listTools(mcpBase);
    const tools = mcpTools.map(mcpToolToOpenAI);

    const messages: OpenAI.Chat.ChatCompletionMessageParam[] = [
      { role: "system", content: AZURE_COPILOT_SYSTEM_PROMPT },
      { role: "user", content: prompt },
    ];

    const toolTraces: ToolTrace[] = [];
    let maxIterations = 10;
    let lastContent = "";

    while (maxIterations-- > 0) {
      const response = await openai.chat.completions.create({
        model: "gpt-4o-mini",
        messages,
        tools: tools.length ? tools : undefined,
        tool_choice: tools.length ? "auto" : undefined,
      });

      const choice = response.choices[0];
      if (!choice) {
        return NextResponse.json({ error: "No completion choice" }, { status: 500 });
      }

      const msg = choice.message;
      if (msg.content) lastContent = typeof msg.content === "string" ? msg.content : msg.content.map(c => c.type === "text" ? c.text : "").join("");

      if (!msg.tool_calls?.length) {
        return NextResponse.json({
          message: lastContent || "Done.",
          toolCalls: toolTraces,
        });
      }

      messages.push({
        role: "assistant",
        content: msg.content || null,
        tool_calls: msg.tool_calls,
      });

      for (const tc of msg.tool_calls) {
        const name = tc.function?.name;
        let args: Record<string, unknown> = {};
        try {
          if (tc.function?.arguments) args = JSON.parse(tc.function.arguments);
        } catch {
          args = {};
        }
        if (dryRun && ["create_resource_group", "deploy_bicep", "assign_policy"].includes(name || "")) {
          args = { ...args, dry_run: true };
        }
        const { text, isError } = await callTool(mcpBase, name || "", args);
        toolTraces.push({ name: name || "unknown", arguments: args, result: text, isError });

        messages.push({
          role: "tool",
          tool_call_id: tc.id!,
          content: text,
        });
      }
    }

    return NextResponse.json({
      message: lastContent || "Stopped after multiple tool rounds.",
      toolCalls: toolTraces,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Unknown error";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
