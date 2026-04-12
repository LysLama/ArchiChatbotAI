var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// src/index.ts
var corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization"
};
var json = /* @__PURE__ */ __name((body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: {
    ...corsHeaders,
    "Content-Type": "application/json; charset=utf-8"
  }
}), "json");
var toString = /* @__PURE__ */ __name((value) => typeof value === "string" ? value : String(value ?? ""), "toString");
function isAuthorized(request, token) {
  const auth = request.headers.get("Authorization");
  if (!auth?.startsWith("Bearer ")) return false;
  return auth.slice("Bearer ".length).trim() === token;
}
__name(isAuthorized, "isAuthorized");
async function embedText(env, input) {
  const model = env.EMBEDDING_MODEL || "@cf/baai/bge-m3";
  const result = await env.AI.run(model, { text: input });
  if (Array.isArray(result)) {
    if (result.length > 0 && Array.isArray(result[0])) return result;
    if (result.length > 0 && typeof result[0] === "number") return [result];
  }
  if (typeof result === "object" && result !== null) {
    const maybeData = result.data;
    if (Array.isArray(maybeData)) {
      if (maybeData.length > 0 && Array.isArray(maybeData[0])) {
        return maybeData;
      }
      const first = maybeData[0];
      if (first && Array.isArray(first.embedding)) {
        return maybeData.map((item) => item.embedding).filter((v) => Array.isArray(v));
      }
    }
    const maybeEmbedding = result.embedding;
    if (Array.isArray(maybeEmbedding)) {
      if (Array.isArray(maybeEmbedding[0])) return maybeEmbedding;
      return [maybeEmbedding];
    }
  }
  throw new Error("Unable to parse embedding response.");
}
__name(embedText, "embedText");
function buildContextFromMatches(matches) {
  return matches.map((match, idx) => {
    const meta = match.metadata ?? {};
    return [
      `[Nguon ${idx + 1}] score=${match.score.toFixed(4)}`,
      `ten_vat_lieu=${toString(meta.ten_vat_lieu)}`,
      `nhom_vat_lieu=${toString(meta.nhom_vat_lieu)}`,
      `nha_cung_cap=${toString(meta.nha_cung_cap)}`,
      `gia_chua_vat=${toString(meta.gia_chua_vat)}`,
      `gia_co_vat=${toString(meta.gia_co_vat)}`,
      `xuat_xu=${toString(meta.xuat_xu)}`,
      `source_file=${toString(meta.source_file)}`,
      `chunk_text=${toString(meta.chunk_text)}`
    ].join("\n");
  }).join("\n\n");
}
__name(buildContextFromMatches, "buildContextFromMatches");
function parseAssistantText(output) {
  if (typeof output === "string") return output;
  if (typeof output === "object" && output !== null) {
    const rec = output;
    if (typeof rec.response === "string") return rec.response;
    if (typeof rec.output_text === "string") return rec.output_text;
    if (Array.isArray(rec.result) && typeof rec.result[0] === "string") {
      return rec.result.join("\n");
    }
  }
  return JSON.stringify(output);
}
__name(parseAssistantText, "parseAssistantText");
function parseTopK(reqTopK, env) {
  const fallback = Number(env.DEFAULT_TOP_K ?? "5");
  const max = Number(env.MAX_TOP_K ?? "12");
  const requested = typeof reqTopK === "number" && Number.isFinite(reqTopK) ? reqTopK : fallback;
  return Math.min(Math.max(1, Math.floor(requested)), max);
}
__name(parseTopK, "parseTopK");
function asStringMap(input) {
  if (!input || typeof input !== "object") return void 0;
  const out = {};
  for (const [k, v] of Object.entries(input)) {
    if (typeof v === "string" && v.trim()) out[k] = v.trim();
  }
  return Object.keys(out).length > 0 ? out : void 0;
}
__name(asStringMap, "asStringMap");
function parseNumeric(value) {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const normalized = value.trim().replace(/,/g, "");
    if (!normalized) return null;
    const n = Number(normalized);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}
__name(parseNumeric, "parseNumeric");
function inferSortMode(question, sortBy) {
  if (sortBy) return sortBy;
  const q = question.toLowerCase();
  const hasTop = q.includes("top");
  const hasPrice = q.includes("gia") || q.includes("gi\xE1");
  if (!(hasTop && hasPrice)) return "relevance";
  if (q.includes("thap nhat") || q.includes("th\u1EA5p nh\u1EA5t") || q.includes("re nhat") || q.includes("r\u1EBB nh\u1EA5t") || q.includes("min")) {
    return "price_asc";
  }
  return "price_desc";
}
__name(inferSortMode, "inferSortMode");
function sanitizeMetadata(input) {
  const out = {};
  for (const [key, value] of Object.entries(input)) {
    if (value === null || value === void 0) {
      out[key] = "";
      continue;
    }
    if (typeof value === "string") {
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
__name(sanitizeMetadata, "sanitizeMetadata");
var src_default = {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: corsHeaders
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
        const body = await request.json();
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
              vectorSize: vectors.length
            },
            500
          );
        }
        const vectorRecords = chunks.map((chunk, idx) => ({
          id: chunk.id,
          values: vectors[idx],
          metadata: {
            ...sanitizeMetadata(chunk.metadata ?? {}),
            // Keep metadata compact to reduce Vectorize payload failures.
            chunk_text: chunk.text.slice(0, 1800)
          }
        }));
        await env.VECTORIZE.upsert(vectorRecords);
        return json({ ok: true, upserted: vectorRecords.length });
      } catch (error) {
        return json(
          {
            error: "Ingest failed",
            stage: "ingest",
            message: error instanceof Error ? error.message : String(error)
          },
          500
        );
      }
    }
    if (url.pathname === "/query" && request.method === "POST") {
      const body = await request.json();
      const question = (body?.question ?? "").trim();
      if (!question) return json({ error: "Missing question" }, 400);
      const topK = parseTopK(body.topK, env);
      const filters = asStringMap(body.filters);
      const embeddingModel = env.EMBEDDING_MODEL || "@cf/baai/bge-m3";
      const sortMode = inferSortMode(question, body.sortBy);
      const priceField = body.priceField || "gia_co_vat";
      const retrievalTopK = sortMode === "relevance" ? topK : Math.min(Math.max(topK * 8, topK), 50);
      const [originalQuestion, embeddings] = await Promise.all([
        Promise.resolve(question),
        embedText(env, question)
      ]);
      const [queryEmbedding] = embeddings;
      const retrieval = await env.VECTORIZE.query(queryEmbedding, {
        topK: retrievalTopK,
        returnMetadata: "all",
        ...filters ? { filter: filters } : {}
      });
      const semanticMatches = retrieval.matches ?? [];
      let selectedMatches = semanticMatches;
      if (sortMode !== "relevance") {
        const withPrice = semanticMatches.map((m) => ({
          match: m,
          price: parseNumeric(m.metadata?.[priceField]) ?? parseNumeric(m.metadata?.gia_chua_vat)
        })).filter((x) => x.price !== null);
        withPrice.sort(
          (a, b) => sortMode === "price_asc" ? a.price - b.price : b.price - a.price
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
      const llmModel = env.LLM_MODEL || "@cf/meta/llama-3.1-8b-instruct-fast";
      const systemPrompt = "Ban la tro ly VLXD. Chi tra loi dua tren context truy xuat. Neu context khong du, hay noi ro thieu du lieu va de xuat thong tin can bo sung. Khi tra loi, uu tien dung tieng Viet ro rang, ngan gon, co can cu.";
      const userPrompt = `Cau hoi goc:
${originalQuestion}

Context truy xuat:
${context || "(Khong co context phu hop)"}

Yeu cau: Tra loi dua tren context. Neu can, liet ke nguon metadata lien quan.`;
      const llmOutput = await env.AI.run(llmModel, {
        messages: [
          { role: "system", content: systemPrompt },
          { role: "user", content: userPrompt }
        ],
        temperature: 0.1,
        max_tokens: 700
      });
      const answer = parseAssistantText(llmOutput);
      const citations = selectedMatches.map((m) => ({
        id: m.id,
        score: m.score,
        metadata: m.metadata ?? {}
      }));
      const trace = {
        input: {
          question: originalQuestion,
          questionLength: originalQuestion.length
        },
        directLlmPath: {
          enabled: true,
          model: llmModel,
          note: "Original user question is preserved and used in final generation."
        },
        encoder: {
          model: embeddingModel,
          vectorDimensions: Array.isArray(queryEmbedding) ? queryEmbedding.length : 0,
          note: "Question is converted into semantic vector for retrieval."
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
            "ten_vat_lieu"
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
              loai_file: "string"
            }
          },
          embeddingSource: {
            description: "Chunk text built from labeled fields: danh_muc, nhom_vat_lieu, ten_vat_lieu, quy_cach, tieu_chuan_ky_thuat, nha_cung_cap, xuat_xu, gia_*",
            sampleLength: context.length
          },
          queryVectorPreview: queryEmbedding.slice(0, 8),
          note: "First stage retrieves semantic candidates by vector similarity; second stage can re-rank by price for 'top gia' queries."
        },
        contextBuilder: {
          contextLength: context.length,
          preview: context.slice(0, 1200),
          note: "Retrieved chunks are merged into grounding context."
        },
        generation: {
          model: llmModel,
          systemPromptPreview: systemPrompt.slice(0, 280),
          userPromptPreview: userPrompt.slice(0, 900),
          note: "Final answer uses both original question and retrieved context."
        }
      };
      return json({
        ok: true,
        answer,
        topK,
        sortMode,
        citations,
        trace
      });
    }
    return json({ error: "Not found" }, 404);
  }
};

// node_modules/wrangler/templates/middleware/middleware-ensure-req-body-drained.ts
var drainBody = /* @__PURE__ */ __name(async (request, env, _ctx, middlewareCtx) => {
  try {
    return await middlewareCtx.next(request, env);
  } finally {
    try {
      if (request.body !== null && !request.bodyUsed) {
        const reader = request.body.getReader();
        while (!(await reader.read()).done) {
        }
      }
    } catch (e) {
      console.error("Failed to drain the unused request body.", e);
    }
  }
}, "drainBody");
var middleware_ensure_req_body_drained_default = drainBody;

// node_modules/wrangler/templates/middleware/middleware-miniflare3-json-error.ts
function reduceError(e) {
  return {
    name: e?.name,
    message: e?.message ?? String(e),
    stack: e?.stack,
    cause: e?.cause === void 0 ? void 0 : reduceError(e.cause)
  };
}
__name(reduceError, "reduceError");
var jsonError = /* @__PURE__ */ __name(async (request, env, _ctx, middlewareCtx) => {
  try {
    return await middlewareCtx.next(request, env);
  } catch (e) {
    const error = reduceError(e);
    return Response.json(error, {
      status: 500,
      headers: { "MF-Experimental-Error-Stack": "true" }
    });
  }
}, "jsonError");
var middleware_miniflare3_json_error_default = jsonError;

// .wrangler/tmp/bundle-zTtIAI/middleware-insertion-facade.js
var __INTERNAL_WRANGLER_MIDDLEWARE__ = [
  middleware_ensure_req_body_drained_default,
  middleware_miniflare3_json_error_default
];
var middleware_insertion_facade_default = src_default;

// node_modules/wrangler/templates/middleware/common.ts
var __facade_middleware__ = [];
function __facade_register__(...args) {
  __facade_middleware__.push(...args.flat());
}
__name(__facade_register__, "__facade_register__");
function __facade_invokeChain__(request, env, ctx, dispatch, middlewareChain) {
  const [head, ...tail] = middlewareChain;
  const middlewareCtx = {
    dispatch,
    next(newRequest, newEnv) {
      return __facade_invokeChain__(newRequest, newEnv, ctx, dispatch, tail);
    }
  };
  return head(request, env, ctx, middlewareCtx);
}
__name(__facade_invokeChain__, "__facade_invokeChain__");
function __facade_invoke__(request, env, ctx, dispatch, finalMiddleware) {
  return __facade_invokeChain__(request, env, ctx, dispatch, [
    ...__facade_middleware__,
    finalMiddleware
  ]);
}
__name(__facade_invoke__, "__facade_invoke__");

// .wrangler/tmp/bundle-zTtIAI/middleware-loader.entry.ts
var __Facade_ScheduledController__ = class ___Facade_ScheduledController__ {
  constructor(scheduledTime, cron, noRetry) {
    this.scheduledTime = scheduledTime;
    this.cron = cron;
    this.#noRetry = noRetry;
  }
  static {
    __name(this, "__Facade_ScheduledController__");
  }
  #noRetry;
  noRetry() {
    if (!(this instanceof ___Facade_ScheduledController__)) {
      throw new TypeError("Illegal invocation");
    }
    this.#noRetry();
  }
};
function wrapExportedHandler(worker) {
  if (__INTERNAL_WRANGLER_MIDDLEWARE__ === void 0 || __INTERNAL_WRANGLER_MIDDLEWARE__.length === 0) {
    return worker;
  }
  for (const middleware of __INTERNAL_WRANGLER_MIDDLEWARE__) {
    __facade_register__(middleware);
  }
  const fetchDispatcher = /* @__PURE__ */ __name(function(request, env, ctx) {
    if (worker.fetch === void 0) {
      throw new Error("Handler does not export a fetch() function.");
    }
    return worker.fetch(request, env, ctx);
  }, "fetchDispatcher");
  return {
    ...worker,
    fetch(request, env, ctx) {
      const dispatcher = /* @__PURE__ */ __name(function(type, init) {
        if (type === "scheduled" && worker.scheduled !== void 0) {
          const controller = new __Facade_ScheduledController__(
            Date.now(),
            init.cron ?? "",
            () => {
            }
          );
          return worker.scheduled(controller, env, ctx);
        }
      }, "dispatcher");
      return __facade_invoke__(request, env, ctx, dispatcher, fetchDispatcher);
    }
  };
}
__name(wrapExportedHandler, "wrapExportedHandler");
function wrapWorkerEntrypoint(klass) {
  if (__INTERNAL_WRANGLER_MIDDLEWARE__ === void 0 || __INTERNAL_WRANGLER_MIDDLEWARE__.length === 0) {
    return klass;
  }
  for (const middleware of __INTERNAL_WRANGLER_MIDDLEWARE__) {
    __facade_register__(middleware);
  }
  return class extends klass {
    #fetchDispatcher = /* @__PURE__ */ __name((request, env, ctx) => {
      this.env = env;
      this.ctx = ctx;
      if (super.fetch === void 0) {
        throw new Error("Entrypoint class does not define a fetch() function.");
      }
      return super.fetch(request);
    }, "#fetchDispatcher");
    #dispatcher = /* @__PURE__ */ __name((type, init) => {
      if (type === "scheduled" && super.scheduled !== void 0) {
        const controller = new __Facade_ScheduledController__(
          Date.now(),
          init.cron ?? "",
          () => {
          }
        );
        return super.scheduled(controller);
      }
    }, "#dispatcher");
    fetch(request) {
      return __facade_invoke__(
        request,
        this.env,
        this.ctx,
        this.#dispatcher,
        this.#fetchDispatcher
      );
    }
  };
}
__name(wrapWorkerEntrypoint, "wrapWorkerEntrypoint");
var WRAPPED_ENTRY;
if (typeof middleware_insertion_facade_default === "object") {
  WRAPPED_ENTRY = wrapExportedHandler(middleware_insertion_facade_default);
} else if (typeof middleware_insertion_facade_default === "function") {
  WRAPPED_ENTRY = wrapWorkerEntrypoint(middleware_insertion_facade_default);
}
var middleware_loader_entry_default = WRAPPED_ENTRY;
export {
  __INTERNAL_WRANGLER_MIDDLEWARE__,
  middleware_loader_entry_default as default
};
//# sourceMappingURL=index.js.map
