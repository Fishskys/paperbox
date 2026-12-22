import { Button, Collapse, Drawer, Grid, Select, Skeleton, Table, Tooltip } from "antd";
import { ArrowUpRight, BookOpen, ChevronLeft, ChevronRight, Info, X } from "lucide-react";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Blank, Failure } from "./components";
import type { Paper, PaperList, SearchResult } from "./contracts";
import { hasOriginal } from "./files";
import { useResource } from "./hooks";
import PaperInformation from "./PaperInformation";
import { readerPath } from "./search-model";

function Inspector({ id }: { id: string }) {
  const [refresh, setRefresh] = useState(0);
  const { data, error, loading } = useResource<Paper>(`/api/papers/${encodeURIComponent(id)}`, refresh);
  if (loading) return <Skeleton active />;
  if (error) return <Failure message={error} retry={() => setRefresh(v => v + 1)} />;
  return data && <PaperInformation paper={data} />;
}

export function RecentPapers() {
  const [refresh, setRefresh] = useState(0);
  const { data, error, loading } = useResource<PaperList>("/api/papers?limit=8&sort=newest", refresh);
  if (loading) return <div className="results"><Skeleton active /></div>;
  if (error) return <Failure message={error} retry={() => setRefresh(v => v + 1)} />;
  return <>
    <div className="discovery-heading"><h2>最近入库</h2>
      <Link className="quiet-link" to="/search/standard?sort=newest">全部论文 <ArrowUpRight size={15} /></Link>
    </div>
    {data?.papers.length ? <DiscoveryList papers={data.papers} /> : <Blank text="论文库暂无论文" />}
  </>;
}

export default function DiscoveryList({ papers, saveScroll }: {
  papers: (SearchResult | Paper)[]; saveScroll?: () => void;
}) {
  const [selected, select] = useState<string>();
  const [sort, setSort] = useState("rank");
  const desktop = Grid.useBreakpoint().lg;
  const location = useLocation();
  const source = { state: { from: location.pathname + location.search }, onClick: saveScroll };
  const ordered = sort === "rank" ? papers : [...papers].sort((a, b) => (b.year || 0) - (a.year || 0));
  const index = ordered.findIndex(paper => paper.paper_id === selected);
  const compact = !desktop || index >= 0;
  const steps = <div className="inline inspector-steps">
    <Tooltip title="上一篇"><Button type="text" aria-label="上一篇" icon={<ChevronLeft size={16} />}
      disabled={index <= 0} onClick={() => select(ordered[index - 1].paper_id)} /></Tooltip>
    <span aria-live="polite">{index + 1} / {ordered.length}</span>
    <Tooltip title="下一篇"><Button type="text" aria-label="下一篇" icon={<ChevronRight size={16} />}
      disabled={index >= ordered.length - 1} onClick={() => select(ordered[index + 1].paper_id)} /></Tooltip>
  </div>;
  const close = () => select(undefined);
  return <>
    {saveScroll && <div className="discovery-heading"><h2>检索结果</h2>
      <Select aria-label="本页排序" value={sort} onChange={setSort} options={[
        { value: "rank", label: "相关性优先" }, { value: "year", label: "本页年份降序" },
      ]} />
    </div>}
    <div className="discovery" onKeyDown={e => { if (e.key === "Escape" && desktop) close(); }}>
      <div className="results">
        <Table<Paper | SearchResult> className="data-table paper-table catalog-table" rowKey="paper_id" tableLayout="fixed"
          dataSource={ordered} pagination={false} rowClassName={paper => selected === paper.paper_id ? "selected-paper" : ""}
          columns={[{ title: "论文", key: "paper", render: (_, paper) => {
          const id = paper.paper_id;
          const result = "evidence" in paper ? paper : undefined;
          const title = paper.title || "未命名论文";
          const toggle = () => select(selected === id ? undefined : id);
          return <article className="search-result paper-cell">
            <div className="result-title">
              {result || hasOriginal(paper) ? <Link to={readerPath(id)} {...source}>{title}</Link>
                : <button type="button" onClick={toggle}>{title}</button>}
            </div>
            <p className="paper-byline">{paper.authors.join(" · ") || "作者未标注"}</p>
            <div className="publication">{compact && paper.year && <strong>{paper.year}</strong>}{compact && paper.venue && <span>{paper.venue}</span>}
              {paper.doi && <code>{paper.doi}</code>}</div>
            {result?.evidence[0] && <p className="evidence-preview">{result.evidence[0].text}</p>}
            {result && <div className="result-footer">
              <Link to={readerPath(id)} {...source}><BookOpen size={14} /> 阅读论文</Link>
              {compact && Number.isFinite(result.score) && <span>相关性得分 {result.score.toFixed(3)}</span>}
            </div>}
            {!!result?.evidence.length && <Collapse ghost items={[{
              key: "evidence", label: `${result.evidence.length} 条命中证据`,
              children: result.evidence.map(item => <div className="evidence" key={item.chunk_id}>
                <div><span className="muted">{item.section || "正文片段"}</span>
                  <Link to={readerPath(id, item.page)} {...source}>{item.page ? `第 ${item.page} 页` : "打开原文"} <ArrowUpRight size={13} /></Link>
                </div><p>{item.text}</p>
              </div>),
            }]} />}
          </article>;
        }},
          { title: "年份", dataIndex: "year", width: 75, hidden: compact, render: year => year || "—" },
          { title: "期刊 / 会议", dataIndex: "venue", width: 160, hidden: compact, render: venue => venue || "—" },
          { title: "相关性", dataIndex: "score", width: 100, hidden: compact || !saveScroll,
            render: score => Number.isFinite(score) ? score.toFixed(3) : "—" },
          { title: "操作", key: "actions", width: compact ? 65 : 85, render: (_, paper) => (
            <Tooltip title="论文信息"><Button type="text" aria-label={`论文信息 ${paper.title || '未命名论文'}`}
              aria-pressed={selected === paper.paper_id} icon={<Info size={16} />}
              onClick={() => select(selected === paper.paper_id ? undefined : paper.paper_id)} /></Tooltip>
          )},
        ]} />
      </div>
      {selected && index >= 0 && (desktop ? <aside className="inspector" aria-label="论文信息">
        <div className="discovery-heading"><h2>论文信息</h2>{steps}<Button type="text" aria-label="关闭论文信息" icon={<X size={17} />} onClick={close} /></div>
        <div className="inspector-body" key={selected}><Inspector id={selected} /></div>
      </aside> : <Drawer title="论文信息" extra={steps} open onClose={close}>
        <Inspector key={selected} id={selected} />
      </Drawer>)}
    </div>
  </>;
}
