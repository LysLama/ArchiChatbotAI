export interface Env {
  AI: Ai;
  VECTORIZE: VectorizeIndex;
  AUTH_TOKEN: string;
  EMBEDDING_MODEL?: string;
  LLM_MODEL?: string;
  DEFAULT_TOP_K?: string;
  MAX_TOP_K?: string;
  VECTOR_INDEX_NAME?: string;
}

type RagChunk = {
  id: string;
  text: string;
  metadata: Record<string, unknown>;
};

type QueryRequest = {
  question: string;
  topK?: number;
  filters?: Record<string, string>;
  debug?: boolean;
  sortBy?: "relevance" | "price_asc" | "price_desc";
  priceField?: "gia_chua_vat" | "gia_co_vat";
};

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: {
      ...corsHeaders,
      "Content-Type": "application/json; charset=utf-8",
    },
  });

const toString = (value: unknown) =>
  typeof value === "string" ? value : String(value ?? "");

function isAuthorized(request: Request, token: string): boolean {
  const auth = request.headers.get("Authorization");
  if (!auth?.startsWith("Bearer ")) return false;
  return auth.slice("Bearer ".length).trim() === token;
}

async function embedText(env: Env, input: string | string[]): Promise<number[][]> {
  const model = (env.EMBEDDING_MODEL || "@cf/baai/bge-m3") as keyof AiModels;
  const result = (await env.AI.run(model, { text: input })) as unknown;

  if (Array.isArray(result)) {
    if (result.length > 0 && Array.isArray(result[0])) return result as number[][];
    if (result.length > 0 && typeof result[0] === "number") return [result as number[]];
  }

  if (typeof result === "object" && result !== null) {
    const maybeData = (result as Record<string, unknown>).data;
    if (Array.isArray(maybeData)) {
      // Common Workers AI embedding shape: { data: number[][], shape: [...] }
      if (maybeData.length > 0 && Array.isArray(maybeData[0])) {
        return maybeData as number[][];
      }
      const first = maybeData[0] as Record<string, unknown> | undefined;
      if (first && Array.isArray(first.embedding)) {
        return maybeData
          .map((item) => (item as Record<string, unknown>).embedding)
          .filter((v): v is number[] => Array.isArray(v));
      }
    }
    const maybeEmbedding = (result as Record<string, unknown>).embedding;
    if (Array.isArray(maybeEmbedding)) {
      if (Array.isArray(maybeEmbedding[0])) return maybeEmbedding as number[][];
      return [maybeEmbedding as number[]];
    }
  }

  throw new Error("Unable to parse embedding response.");
}

function buildContextFromMatches(matches: VectorizeMatch[]): string {
  return matches
    .map((match, idx) => {
      const meta = (match.metadata ?? {}) as Record<string, unknown>;
      return [
        `[Nguon ${idx + 1}] score=${match.score.toFixed(4)}`,
        `ten_vat_lieu=${toString(meta.ten_vat_lieu)}`,
        `nhom_vat_lieu=${toString(meta.nhom_vat_lieu)}`,
        `nha_cung_cap=${toString(meta.nha_cung_cap)}`,
        `gia_chua_vat=${toString(meta.gia_chua_vat)}`,
        `gia_co_vat=${toString(meta.gia_co_vat)}`,
        `xuat_xu=${toString(meta.xuat_xu)}`,
        `source_file=${toString(meta.source_file)}`,
        `chunk_text=${toString(meta.chunk_text)}`,
      ].join("\n");
    })
    .join("\n\n");
}

function parseAssistantText(output: unknown): string {
  if (typeof output === "string") return output;
  if (typeof output === "object" && output !== null) {
    const rec = output as Record<string, unknown>;
    if (typeof rec.response === "string") return rec.response;
    if (typeof rec.output_text === "string") return rec.output_text;
    if (Array.isArray(rec.result) && typeof rec.result[0] === "string") {
      return rec.result.join("\n");
    }
  }
  return JSON.stringify(output);
}

function parseTopK(reqTopK: number | undefined, env: Env): number {
  const fallback = Number(env.DEFAULT_TOP_K ?? "5");
  const max = Number(env.MAX_TOP_K ?? "12");
  const requested = typeof reqTopK === "number" && Number.isFinite(reqTopK) ? reqTopK : fallback;
  return Math.min(Math.max(1, Math.floor(requested)), max);
}

function asStringMap(input: unknown): Record<string, string> | undefined {
  if (!input || typeof input !== "object") return undefined;
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(input as Record<string, unknown>)) {
    if (typeof v === "string" && v.trim()) out[k] = v.trim();
  }
  return Object.keys(out).length > 0 ? out : undefined;
}

function parseNumeric(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const raw = value.trim();
    if (!raw) return null;

    let normalized = raw;
    if (normalized.includes(".") && normalized.includes(",")) {
      // Decide decimal separator by the last separator occurrence.
      if (normalized.lastIndexOf(",") > normalized.lastIndexOf(".")) {
        normalized = normalized.replace(/\./g, "").replace(/,/g, ".");
      } else {
        normalized = normalized.replace(/,/g, "");
      }
    } else if (normalized.includes(".")) {
      const parts = normalized.split(".");
      if (parts.length > 1 && parts.slice(1).every((p) => p.length === 3)) {
        normalized = parts.join("");
      }
    } else if (normalized.includes(",")) {
      const parts = normalized.split(",");
      if (parts.length > 1 && parts.slice(1).every((p) => p.length === 3)) {
        normalized = parts.join("");
      } else {
        normalized = normalized.replace(/,/g, ".");
      }
    }

    const n = Number(normalized);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function inferSortMode(
  question: string,
  sortBy?: QueryRequest["sortBy"],
): "relevance" | "price_asc" | "price_desc" {
  if (sortBy) return sortBy;
  const q = question.toLowerCase();
  const hasTop = q.includes("top");
  const hasPrice = q.includes("gia") || q.includes("giá");

  const wantsCheapest =
    q.includes("thap nhat") ||
    q.includes("thấp nhất") ||
    q.includes("re nhat") ||
    q.includes("rẻ nhất") ||
    q.includes("gia re") ||
    q.includes("giá rẻ") ||
    q.includes("min");

  const wantsHighest =
    q.includes("cao nhat") ||
    q.includes("cao nhất") ||
    q.includes("dat nhat") ||
    q.includes("đắt nhất") ||
    q.includes("max") ||
    q.includes("lon nhat") ||
    q.includes("lớn nhất");

  if (hasPrice && wantsCheapest) return "price_asc";
  if (hasPrice && wantsHighest) return "price_desc";
  if (!(hasTop && hasPrice)) return "relevance";

  if (wantsCheapest) {
    return "price_asc";
  }
  return "price_desc";
}

function sanitizeMetadata(input: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(input)) {
    if (value === null || value === undefined) {
      out[key] = "";
      continue;
    }
    if (typeof value === "string") {
      // Keep metadata compact to avoid Vectorize runtime failures on long values.
      out[key] = value.slice(0, 500);
      continue;
    }
    if (typeof value === "number" || typeof value === "boolean") {
      out[key] = value;
      continue;
    }
    out[key] = String(value).slice(0, 500);
  }
  return out;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: corsHeaders,
      });
    }

    if (url.pathname === "/health" && request.method === "GET") {
      return json({ ok: true, service: "rag-vlxd-api" });
    }

    if (url.pathname === "/ingest" && request.method === "POST") {
      if (!isAuthorized(request, env.AUTH_TOKEN)) {
        return json({ error: "Unauthorized" }, 401);
      }

      try {
        const body = (await request.json()) as { chunks?: RagChunk[] };
        const chunks = body?.chunks ?? [];
        if (!Array.isArray(chunks) || chunks.length === 0) {
          return json({ error: "Missing chunks[]" }, 400);
        }

        const texts = chunks.map((chunk) => chunk.text);
        const vectors = await embedText(env, texts);
        if (vectors.length !== chunks.length) {
          return json(
            {
              error: "Embedding count mismatch.",
              stage: "embed",
              batchSize: chunks.length,
              vectorSize: vectors.length,
            },
            500,
          );
        }

        const vectorRecords: VectorizeVector[] = chunks.map((chunk, idx) => ({
          id: chunk.id,
          values: vectors[idx],
          metadata: {
            ...sanitizeMetadata(chunk.metadata ?? {}),
            // Keep metadata compact to reduce Vectorize payload failures.
            chunk_text: chunk.text.slice(0, 1800),
          },
        }));

        await env.VECTORIZE.upsert(vectorRecords);
        return json({ ok: true, upserted: vectorRecords.length });
      } catch (error) {
        return json(
          {
            error: "Ingest failed",
            stage: "ingest",
            message: error instanceof Error ? error.message : String(error),
          },
          500,
        );
      }
    }

    if (url.pathname === "/query" && request.method === "POST") {
      const body = (await request.json()) as QueryRequest;
      const question = (body?.question ?? "").trim();
      if (!question) return json({ error: "Missing question" }, 400);

      const topK = parseTopK(body.topK, env);
      const filters = asStringMap(body.filters);
      const embeddingModel = env.EMBEDDING_MODEL || "@cf/baai/bge-m3";
      const sortMode = inferSortMode(question, body.sortBy);
      const priceField = body.priceField || "gia_co_vat";
      const qLower = question.toLowerCase();
      const asksCement = qLower.includes("xi măng") || qLower.includes("xi mang");
      const retrievalTopK =
        sortMode === "relevance" ? topK : Math.min(Math.max(topK * 8, topK), 50);

      // Execute dual-path in parallel: keep original question + compute embedding for retrieval.
      const [originalQuestion, embeddings] = await Promise.all([
        Promise.resolve(question),
        embedText(env, question),
      ]);
      const [queryEmbedding] = embeddings;
      const retrieval = await env.VECTORIZE.query(queryEmbedding, {
        topK: retrievalTopK,
        returnMetadata: "all",
        ...(filters ? { filter: filters } : {}),
      });

      const semanticMatches = retrieval.matches ?? [];
      let selectedMatches = semanticMatches;
      if (sortMode !== "relevance") {
        const withPrice = semanticMatches
          .map((m) => {
            const metadata = (m.metadata as Record<string, unknown> | null) ?? {};
            const danhMuc = toString(metadata.danh_muc).toLowerCase();
            const isCementCategory =
              danhMuc.includes("xi măng") || danhMuc.includes("xi mang");
            if (asksCement && !isCementCategory) {
              return { match: m, price: null };
            }

            let price =
              parseNumeric(metadata[priceField]) ??
              parseNumeric(metadata.gia_chua_vat);

            // Data-quality guardrail: cement price in source is always at least thousands VND.
            if (asksCement && price !== null && price < 1000) {
              price = null;
            }

            return { match: m, price };
          })
          .filter((x) => x.price !== null) as Array<{ match: VectorizeMatch; price: number }>;

        withPrice.sort((a, b) =>
          sortMode === "price_asc" ? a.price - b.price : b.price - a.price,
        );

        const ranked = withPrice.slice(0, topK).map((x) => x.match);
        if (ranked.length < topK) {
          const seen = new Set(ranked.map((m) => m.id));
          for (const candidate of semanticMatches) {
            if (seen.has(candidate.id)) continue;
            ranked.push(candidate);
            seen.add(candidate.id);
            if (ranked.length >= topK) break;
          }
        }
        selectedMatches = ranked;
      } else {
        selectedMatches = semanticMatches.slice(0, topK);
      }

      const context = buildContextFromMatches(selectedMatches);
      const llmModel = (env.LLM_MODEL || "@cf/meta/llama-3.1-8b-instruct-fast") as keyof AiModels;

      const systemPrompt =
        "Ban la tro ly VLXD. Chi tra loi dua tren context truy xuat. " +
        "Neu context khong du, hay noi ro thieu du lieu va de xuat thong tin can bo sung. " +
        "Khi tra loi, uu tien dung tieng Viet ro rang, ngan gon, co can cu.";
      const userPrompt =
        `Cau hoi goc:\n${originalQuestion}\n\n` +
        `Context truy xuat:\n${context || "(Khong co context phu hop)" }\n\n` +
        "Yeu cau: Tra loi dua tren context. Neu can, liet ke nguon metadata lien quan.";

      const llmOutput = await env.AI.run(llmModel, {
        messages: [
          { role: "system", content: systemPrompt },
          { role: "user", content: userPrompt },
        ],
        temperature: 0.1,
        max_tokens: 700,
      });

      const answer = parseAssistantText(llmOutput);
      const citations = selectedMatches.map((m) => ({
        id: m.id,
        score: m.score,
        metadata: m.metadata ?? {},
      }));

      const trace = {
        input: {
          question: originalQuestion,
          questionLength: originalQuestion.length,
        },
        directLlmPath: {
          enabled: true,
          model: llmModel,
          note: "Original user question is preserved and used in final generation.",
        },
        encoder: {
          model: embeddingModel,
          vectorDimensions: Array.isArray(queryEmbedding) ? queryEmbedding.length : 0,
          note: "Question is converted into semantic vector for retrieval.",
        },
        vectorDatabase: {
          retrievalType: "semantic_vector_search",
          similarityMetric: "cosine",
          indexName: env.VECTOR_INDEX_NAME || "rag-vlxd-index",
          topK,
          retrievalTopK,
          filters: filters ?? {},
          semanticCandidates: semanticMatches.length,
          selectedCount: selectedMatches.length,
          sortMode,
          sortField: sortMode === "relevance" ? null : priceField,
          filterableFields: [
            "nhom_vat_lieu",
            "nha_cung_cap",
            "xuat_xu",
            "loai_file",
            "danh_muc",
            "ten_vat_lieu",
          ],
          recordSchema: {
            id: "vlxd-<sha256-prefix>",
            vector: "embedding(text)",
            metadata: {
              ten_vat_lieu: "string",
              nhom_vat_lieu: "string",
              nha_cung_cap: "string",
              gia_chua_vat: "number|string|null",
              gia_co_vat: "number|string|null",
              source_file: "string",
              loai_file: "string",
            },
          },
          embeddingSource: {
            description:
              "Chunk text built from labeled fields: danh_muc, nhom_vat_lieu, ten_vat_lieu, quy_cach, tieu_chuan_ky_thuat, nha_cung_cap, xuat_xu, gia_*",
            sampleLength: context.length,
          },
          queryVectorPreview: queryEmbedding.slice(0, 8),
          note:
            "First stage retrieves semantic candidates by vector similarity; second stage can re-rank by price for 'top gia' queries.",
        },
        contextBuilder: {
          contextLength: context.length,
          preview: context.slice(0, 1200),
          note: "Retrieved chunks are merged into grounding context.",
        },
        generation: {
          model: llmModel,
          systemPromptPreview: systemPrompt.slice(0, 280),
          userPromptPreview: userPrompt.slice(0, 900),
          note: "Final answer uses both original question and retrieved context.",
        },
      };

      return json({
        ok: true,
        answer,
        topK,
        sortMode,
        citations,
        trace,
      });
    }

    return json({ error: "Not found" }, 404);
  },
};
