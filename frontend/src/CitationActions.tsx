import { App, Button, Input, Popover, Segmented } from "antd";
import { Copy, Quote } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { authHeaders, checkResponse, errorMessage } from "./api";

type Format = "bibtex" | "ris";

async function citationText(paperId: string, format: Format | "text", signal?: AbortSignal) {
  const timeout = AbortSignal.timeout(30000);
  const response = await fetch(`/api/papers/${encodeURIComponent(paperId)}/citation?format=${format}`, {
    headers: authHeaders(), signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  checkResponse(response.status, response.ok ? {} : await response.json().catch(() => null));
  return response.text();
}

async function copyText(text: string) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const previous = document.activeElement;
  const input = document.createElement("textarea");
  input.value = text;
  input.readOnly = true;
  input.style.position = "fixed";
  input.style.opacity = "0";
  document.body.appendChild(input);
  try {
    input.select();
    if (!document.execCommand("copy")) throw new Error("浏览器未允许复制");
  } finally {
    input.remove();
    if (previous instanceof HTMLElement) previous.focus({ preventScroll: true });
  }
}

function CitationPreview({ paperId }: { paperId: string }) {
  const { message } = App.useApp();
  const [format, setFormat] = useState<Format>("bibtex");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    citationText(paperId, format, controller.signal).then(value => {
      if (controller.signal.aborted) return;
      if (value.trim()) setText(value);
      else setError("暂无引用内容");
    }).catch(failure => {
      if (!controller.signal.aborted) setError(errorMessage(failure));
    });
    return () => controller.abort();
  }, [paperId, format, retry]);
  async function copy() {
    try {
      await copyText(text);
      void message.success("引用已复制");
    } catch { void message.error("复制失败，请选中引用内容手动复制"); }
  }
  return <div className="citation-preview">
    <div className="citation-actions">
      <Segmented<Format> aria-label="引用格式" value={format}
        options={[{ label: "BibTeX", value: "bibtex" }, { label: "RIS", value: "ris" }]}
        onChange={value => { setText(""); setError(""); setFormat(value); }} />
      <Button icon={<Copy size={16} />} disabled={!text} onClick={copy}>复制内容</Button>
    </div>
    {error ? <div role="alert">{error} <Button onClick={() => { setError(""); setRetry(n => n + 1); }}>重试</Button></div> :
      <Input.TextArea aria-label="引用内容" readOnly rows={7} spellCheck={false} value={text} placeholder="正在读取引用…" />}
  </div>;
}

export default function CitationActions({ paperId }: { paperId: string }) {
  const { message } = App.useApp();
  const [busy, setBusy] = useState(false);
  const guard = useRef(false);
  async function citation() {
    if (guard.current) return;
    guard.current = true; setBusy(true);
    try {
      await copyText(await citationText(paperId, "text"));
      void message.success("引用已复制");
    } catch (error) { void message.error(`引用操作失败：${errorMessage(error)}`); }
    finally { guard.current = false; setBusy(false); }
  }
  return <div className="citation-actions" role="group" aria-label="引用操作">
    <Button icon={<Copy size={16} />} loading={busy} onClick={citation}>复制引用</Button>
    <Popover trigger="click" placement="bottom" destroyOnHidden content={<CitationPreview key={paperId} paperId={paperId} />}>
      <Button icon={<Quote size={16} />}>引用格式</Button>
    </Popover>
  </div>;
}
