import type {
  Beat,
  PipelineResult,
  RenderJobStatus,
  TimelineAudioManifest,
  ValidationResult,
  VideoScript,
  VoiceDirection,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export async function generateScriptApi(params: {
  tema: string;
  idioma: "pt-BR" | "en-US";
  concretude: "fisico" | "abstrato";
}): Promise<PipelineResult> {
  return postJson<PipelineResult>("/api/v1/scripts/generate", params);
}

export async function validateScriptApi(script: VideoScript): Promise<ValidationResult> {
  return postJson<ValidationResult>("/api/v1/scripts/validate", script);
}

export async function synthesizeAudioApi(
  script: VideoScript,
  voiceId?: string,
): Promise<{
  script: VideoScript;
  manifest: TimelineAudioManifest;
}> {
  return postJson("/api/v1/audio/synthesize", {
    script,
    ...(voiceId ? { voice_id: voiceId } : {}),
  });
}

export async function regenerateBeatAudioApi(params: {
  script: VideoScript;
  beat_id: string;
  new_voice_direction: VoiceDirection;
  voice_id?: string;
}): Promise<{ beat: Beat }> {
  return postJson("/api/v1/audio/regenerate-beat", params);
}

export async function huntMediaApi(script: VideoScript): Promise<{ script: VideoScript }> {
  return postJson("/api/v1/media/hunt", { script });
}

export async function selectCandidateApi(params: {
  script: VideoScript;
  beat_id: string;
  candidate_id: string;
}): Promise<{ beat: Beat; script: VideoScript }> {
  return postJson("/api/v1/media/select-candidate", params);
}

export async function startRenderApi(params: {
  script: VideoScript;
  manifest: TimelineAudioManifest;
}): Promise<RenderJobStatus> {
  return postJson<RenderJobStatus>("/api/v1/render/start", params);
}

export async function getRenderStatusApi(jobId: string): Promise<RenderJobStatus> {
  const res = await fetch(`${API_BASE}/api/v1/render/status/${jobId}`);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return (await res.json()) as RenderJobStatus;
}

export function getRenderDownloadUrl(jobId: string): string {
  return `${API_BASE}/api/v1/render/download/${jobId}`;
}
