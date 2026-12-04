import "server-only";

// ─────────────────────────────────────────────────────────────────────────────
// AgentRouter client targeting DeepSeek-V4.1-Flash via OpenAI-compatible
// Chat Completions (/v1/chat/completions).
//
// Configure AGENTROUTER_API_KEY (required), plus optional overrides:
//   AGENTROUTER_BASE_URL (default: https://agentrouter.org/v1)
//   AGENTROUTER_MODEL    (default: deepseek-v4.1-flash)
// ─────────────────────────────────────────────────────────────────────────────

const DEFAULT_BASE_URL = "https://agentrouter.org/v1";
const DEFAULT_MODEL = "deepseek-v4.1-flash";
const REQUEST_TIMEOUT_MS = 25_000;

interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

interface ChatCompletionPayload {
  model: string;
  messages: ChatMessage[];
  temperature: number;
  max_tokens: number;
  response_format?: { type: "json_object" };
  stream?: boolean;
}

interface ChatCompletionResponse {
  choices?: Array<{
    message?: {
      content?: string | null;
    };
  }>;
  error?: {
    message?: string;
    code?: string;
  };
}

export class AgentRouterError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AgentRouterError";
    this.status = status;
  }
}

export function getAgentRouterConfig() {
  const apiKey = process.env.AGENTROUTER_API_KEY?.trim();
  const rawBaseUrl = (process.env.AGENTROUTER_BASE_URL?.trim() || DEFAULT_BASE_URL).replace(/\/+$/, "");
  const endpoint = rawBaseUrl.endsWith("/chat/completions")
    ? rawBaseUrl
    : `${rawBaseUrl}/chat/completions`;
  const model = process.env.AGENTROUTER_MODEL?.trim() || DEFAULT_MODEL;
  return { apiKey, endpoint, model };
}

function isRetryableStatus(status: number): boolean {
  return status === 429 || status === 502 || status === 503 || status === 504;
}

function parseRetryAfterMs(headerVal: string | null, errorMsg: string, capMs = 4000): number {
  if (headerVal) {
    const seconds = Number(headerVal);
    if (Number.isFinite(seconds) && seconds > 0) {
      return Math.min(Math.ceil(seconds * 1000), capMs);
    }
  }
  const match = /try again in ([\d.]+)s/i.exec(errorMsg);
  if (match) {
    return Math.min(Math.ceil(parseFloat(match[1]) * 1000), capMs);
  }
  return Math.min(1500, capMs);
}

async function extractErrorMessage(res: Response): Promise<string> {
  try {
    const text = await res.text();
    if (!text) return `AgentRouter HTTP ${res.status}`;
    if (/^\s*<(?:!doctype|html)\b/i.test(text) || res.headers.get("content-type")?.includes("text/html")) {
      return `AgentRouter returned an HTML page (HTTP ${res.status}) instead of JSON — check AGENTROUTER_BASE_URL or upstream WAF/Cloudflare blocking.`;
    }
    try {
      const parsed = JSON.parse(text) as { error?: { message?: string }; message?: string };
      return parsed.error?.message || parsed.message || text;
    } catch {
      return text;
    }
  } catch {
    return `AgentRouter HTTP ${res.status}`;
  }
}

async function parseChatCompletionJSON(res: Response, endpoint: string): Promise<ChatCompletionResponse> {
  const raw = await res.text();
  if (/^\s*<(?:!doctype|html)\b/i.test(raw) || res.headers.get("content-type")?.includes("text/html")) {
    throw new AgentRouterError(
      `Upstream returned HTML (HTTP ${res.status}) from ${endpoint} instead of JSON. This usually means Cloudflare/WAF blocked the request or AGENTROUTER_BASE_URL is incorrect.`,
      res.status || 502,
    );
  }
  try {
    return JSON.parse(raw) as ChatCompletionResponse;
  } catch {
    throw new AgentRouterError(
      `Upstream returned invalid JSON from ${endpoint}: ${raw.slice(0, 120)}`,
      res.status || 502,
    );
  }
}

async function postChatCompletion(
  payload: ChatCompletionPayload,
): Promise<{ res: Response; endpoint: string }> {
  const { apiKey, endpoint } = getAgentRouterConfig();
  if (!apiKey) {
    throw new AgentRouterError("AGENTROUTER_API_KEY is not configured", 500);
  }

  const doFetch = (body: ChatCompletionPayload) =>
    fetch(endpoint, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });

  let activePayload: ChatCompletionPayload = payload;
  let res = await doFetch(activePayload);

  // If the upstream gateway rejects response_format on this model, retry once without it.
  if (res.status === 400 && activePayload.response_format) {
    const msg = await extractErrorMessage(res);
    if (/response_format|json_object/i.test(msg)) {
      console.warn("[AgentRouter] Gateway rejected response_format; retrying without it.");
      const { response_format: _omitted, ...fallbackPayload } = activePayload;
      void _omitted;
      activePayload = fallbackPayload;
      res = await doFetch(activePayload);
    } else {
      throw new AgentRouterError(msg, res.status);
    }
  }

  if (isRetryableStatus(res.status)) {
    const msg = await extractErrorMessage(res);
    const waitMs = parseRetryAfterMs(res.headers.get("retry-after"), msg);
    console.warn(`[AgentRouter] HTTP ${res.status} (${msg}). Retrying in ${waitMs}ms…`);
    await new Promise((resolve) => setTimeout(resolve, waitMs));
    res = await doFetch(activePayload);
  }

  if (!res.ok) {
    const msg = await extractErrorMessage(res);
    throw new AgentRouterError(msg, res.status);
  }

  return { res, endpoint };
}

function stripReasoningTags(text: string): string {
  return text.replace(/<think>[\s\S]*?<\/think>/gi, "").trim();
}

export function extractJSONFromText<T>(rawContent: string): T {
  let raw = stripReasoningTags(rawContent)
    .replace(/```json/gi, "")
    .replace(/```/g, "")
    .trim();

  const start = raw.indexOf("{");
  const end = raw.lastIndexOf("}");
  if (start !== -1 && end !== -1 && end >= start) {
    raw = raw.slice(start, end + 1);
  }

  return JSON.parse(raw) as T;
}

/** Generate a structured JSON response via AgentRouter (`deepseek-v4.1-flash`). */
export async function generateJSON<T>(
  systemPrompt: string,
  userPrompt: string,
  maxTokens = 4096,
): Promise<T> {
  const { model } = getAgentRouterConfig();
  const { res, endpoint } = await postChatCompletion({
    model,
    messages: [
      { role: "system", content: systemPrompt },
      { role: "user", content: userPrompt },
    ],
    temperature: 0.1,
    max_tokens: maxTokens,
    response_format: { type: "json_object" },
  });

  const data = await parseChatCompletionJSON(res, endpoint);
  const content = data.choices?.[0]?.message?.content ?? "{}";
  return extractJSONFromText<T>(content);
}

/** Generate plain text via AgentRouter (`deepseek-v4.1-flash`). */
export async function generateText(
  systemPrompt: string,
  userPrompt: string,
): Promise<string> {
  const { model } = getAgentRouterConfig();
  const { res, endpoint } = await postChatCompletion({
    model,
    messages: [
      { role: "system", content: systemPrompt },
      { role: "user", content: userPrompt },
    ],
    temperature: 0.4,
    max_tokens: 1024,
  });

  const data = await parseChatCompletionJSON(res, endpoint);
  return stripReasoningTags(data.choices?.[0]?.message?.content ?? "");
}

/** Generate a streaming chat-completions response via AgentRouter (`deepseek-v4.1-flash`). */
export async function generateStream(
  systemPrompt: string,
  userPrompt: string,
): Promise<ReadableStream<Uint8Array> | null> {
  const { model } = getAgentRouterConfig();
  const { res } = await postChatCompletion({
    model,
    messages: [
      { role: "system", content: systemPrompt },
      { role: "user", content: userPrompt },
    ],
    temperature: 0.4,
    max_tokens: 1024,
    stream: true,
  });

  return res.body;
}
