import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import cytoscape from 'cytoscape';
import { Download, Maximize2, Play, Search, ZoomIn, ZoomOut } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader } from '../components/UI';

const LAYER_COLORS: Record<string, string> = {
  visual: '#233B59',
  cultural: '#39877F',
  linking: '#7198BB',
};

export function KnowledgeGraphPage() {
  const cyContainerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const [layer, setLayer] = useState('all');
  const [searchNode, setSearchNode] = useState('');
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [sparqlText, setSparqlText] = useState('');
  const [selectedCQ, setSelectedCQ] = useState('CQ1');

  const { data: graphData, isLoading, error } = useQuery({
    queryKey: ['kg-graph', layer],
    queryFn: () => api.kgGraph(layer, 'all', 220),
  });

  const { data: cqList } = useQuery({
    queryKey: ['cq-list'],
    queryFn: api.listCompetencyQueries,
  });

  const runSparql = useMutation({
    mutationFn: (q: string) => api.runSparql(q),
  });

  useEffect(() => {
    if (cqList?.queries?.length && !sparqlText) {
      setSparqlText(cqList.queries[0].sparql);
    }
  }, [cqList, sparqlText]);

  useEffect(() => {
    if (!cyContainerRef.current || !graphData || graphData.node_count === 0) return;

    const cy = cytoscape({
      container: cyContainerRef.current,
      elements: [...graphData.nodes, ...graphData.edges],
      style: [
        {
          selector: 'node',
          style: {
            'background-color': (ele: any) => LAYER_COLORS[ele.data('layer')] || '#233B59',
            label: 'data(label)',
            color: '#263445',
            'font-size': '10px',
            'font-family': 'Inter, sans-serif',
            'text-valign': 'bottom',
            'text-margin-y': 4,
            width: 22,
            height: 22,
            'border-width': 2,
            'border-color': '#FFFFFF',
          },
        },
        {
          selector: 'node:selected',
          style: {
            'border-width': 3,
            'border-color': '#C18B43',
            width: 28,
            height: 28,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.4,
            'line-color': '#C7D3DF',
            'target-arrow-color': '#7198BB',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            label: 'data(label)',
            'font-size': '8px',
            color: '#788596',
            'text-rotation': 'autorotate',
          },
        },
      ],
      layout: {
        name: 'cose',
        animate: false,
        nodeRepulsion: () => 5000,
        idealEdgeLength: () => 90,
      },
    });

    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      const connected = node.connectedEdges().map((e: any) => ({
        predicate: e.data('label'),
        source: e.source().data('label'),
        target: e.target().data('label'),
      }));
      setSelectedNode({ ...node.data(), relationships: connected });
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [graphData]);

  const handleSearchFocus = () => {
    if (!cyRef.current || !searchNode.trim()) return;
    const q = searchNode.toLowerCase();
    const match = cyRef.current.nodes().filter((n) => String(n.data('label')).toLowerCase().includes(q));
    if (match.length > 0) {
      cyRef.current.elements().unselect();
      match[0].select();
      cyRef.current.animate({ fit: { eles: match[0].closedNeighborhood(), padding: 50 } }, { duration: 250 });
      setSelectedNode({ ...match[0].data(), relationships: [] });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Graph Explorer"
        description="Visualisasi aktual tiga lapisan RDF dari Oxigraph (Visual Features, Cultural Claims, Linking) beserta SPARQL viewer."
        actions={
          <>
            <a href="/api/kg/export?fmt=nquads" className="btn-outline">
              <Download className="w-4 h-4" /> Export N-Quads
            </a>
            <a href="/api/kg/export?fmt=trig" className="btn-outline">
              <Download className="w-4 h-4" /> Export TriG
            </a>
          </>
        }
      />

      {/* Filter & Controls */}
      <div className="card p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {[
            ['all', 'Semua Lapisan'],
            ['visual', '1. Visual Features'],
            ['cultural', '2. Cultural Claims'],
            ['linking', '3. Linking Layer'],
          ].map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setLayer(k)}
              className={`px-3 py-1.5 rounded-lg border font-medium transition-colors ${
                layer === k
                  ? 'bg-[#233B59] text-white border-[#233B59]'
                  : 'bg-white text-[#263445] border-[#E7EBF0] hover:bg-[#F7F8FA]'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#788596] absolute left-2.5 top-2.5" />
            <input
              className="input-base pl-8 py-1.5 text-xs w-48"
              placeholder="Cari node..."
              value={searchNode}
              onChange={(e) => setSearchNode(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearchFocus()}
            />
          </div>
          <button className="btn-outline p-1.5" onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 1.2)} title="Zoom In">
            <ZoomIn className="w-4 h-4" />
          </button>
          <button className="btn-outline p-1.5" onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 0.8)} title="Zoom Out">
            <ZoomOut className="w-4 h-4" />
          </button>
          <button className="btn-outline p-1.5" onClick={() => cyRef.current?.fit(undefined, 30)} title="Fit">
            <Maximize2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={(error as Error).message} />}

      {isLoading ? (
        <LoadingSpinner />
      ) : !graphData || graphData.node_count === 0 ? (
        <EmptyState
          title="Knowledge Graph Oxigraph Masih Kosong"
          description="Ekstrak gambar atau impor klaim budaya dari Ulospedia agar graf tiga lapisan terisi setelah lolos validasi SHACL."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="card lg:col-span-2 p-3">
            <div className="flex items-center justify-between text-xs text-[#788596] px-2 pb-2 border-b border-[#E7EBF0]">
              <span>Menampilkan {graphData.node_count} node • {graphData.edge_count} relasi dari Oxigraph</span>
              <div className="flex items-center gap-3">
                <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-full bg-[#233B59] inline-block" /> Visual</span>
                <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-full bg-[#39877F] inline-block" /> Cultural</span>
                <span className="flex items-center gap-1"><i className="w-2.5 h-2.5 rounded-full bg-[#7198BB] inline-block" /> Linking</span>
              </div>
            </div>
            <div ref={cyContainerRef} className="w-full h-[460px] bg-[#F7F8FA]/50 rounded-b-lg" />
          </div>

          <div className="card p-4 space-y-3 text-xs overflow-y-auto max-h-[510px]">
            <h3 className="text-sm font-semibold text-[#263445] border-b border-[#E7EBF0] pb-2">
              Inspeksi Node Terpilih
            </h3>
            {selectedNode ? (
              <div className="space-y-3">
                <div>
                  <div className="text-[11px] text-[#788596]">Entity ID</div>
                  <div className="font-mono text-[11px] break-all text-[#233B59]">{selectedNode.id}</div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <div className="text-[11px] text-[#788596]">Tipe</div>
                    <div className="font-semibold">{selectedNode.type}</div>
                  </div>
                  <div>
                    <div className="text-[11px] text-[#788596]">Lapisan</div>
                    <div className="font-semibold capitalize">{selectedNode.layer}</div>
                  </div>
                </div>
                <div>
                  <div className="text-[11px] text-[#788596] mb-1">Properti</div>
                  <pre className="bg-[#F7F8FA] p-2.5 rounded-lg border border-[#E7EBF0] text-[11px] overflow-x-auto">
                    {JSON.stringify(selectedNode.properties || {}, null, 2)}
                  </pre>
                </div>
                {selectedNode.relationships?.length > 0 && (
                  <div>
                    <div className="text-[11px] text-[#788596] mb-1">Relasi ({selectedNode.relationships.length})</div>
                    <ul className="space-y-1">
                      {selectedNode.relationships.slice(0, 15).map((r: any, i: number) => (
                        <li key={i} className="text-[11px] bg-[#F7F8FA] px-2 py-1 rounded border border-[#E7EBF0]">
                          <b>{r.source}</b> → <span className="text-[#39877F]">{r.predicate}</span> → <b>{r.target}</b>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-[#788596]">Klik node mana saja pada graf untuk melihat Entity ID, tipe, properti, relasi, dan provenance.</p>
            )}
          </div>
        </div>
      )}

      {/* SPARQL Query Viewer (CQ1-CQ9 & CB1-CB5) */}
      <div className="card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#263445]">SPARQL Competency Query Viewer (CQ1–CQ9 & CB1–CB5)</h3>
          <div className="flex items-center gap-2">
            <select
              className="input-base py-1.5 text-xs w-72"
              value={selectedCQ}
              onChange={(e) => {
                setSelectedCQ(e.target.value);
                const found = (cqList?.queries || []).find((q: any) => q.code === e.target.value);
                if (found) setSparqlText(found.sparql);
              }}
            >
              {(cqList?.queries || []).map((q: any) => (
                <option key={q.code} value={q.code}>
                  {q.code} ({q.domain}) — {q.title}
                </option>
              ))}
            </select>
            <button
              className="btn-primary py-1.5 text-xs"
              onClick={() => runSparql.mutate(sparqlText)}
              disabled={runSparql.isPending}
            >
              <Play className="w-3.5 h-3.5" /> Jalankan SPARQL
            </button>
          </div>
        </div>

        <textarea
          className="input-base font-mono text-xs h-36"
          value={sparqlText}
          onChange={(e) => setSparqlText(e.target.value)}
        />

        {runSparql.isError && <ErrorBanner message={(runSparql.error as Error).message} />}
        {runSparql.isSuccess && (
          <div className="space-y-2">
            <div className="text-xs text-[#788596]">
              Hasil SPARQL: <b>{runSparql.data.count ?? runSparql.data.rows?.length ?? 0}</b> baris
            </div>
            <div className="overflow-x-auto max-h-64 border border-[#E7EBF0] rounded-lg">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F7F8FA] border-b border-[#E7EBF0] text-[#788596]">
                  <tr>
                    {(runSparql.data.variables || []).map((v: string) => (
                      <th key={v} className="py-2 px-3 font-medium">{v}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E7EBF0]">
                  {(runSparql.data.rows || []).map((row: any, idx: number) => (
                    <tr key={idx}>
                      {(runSparql.data.variables || []).map((v: string) => (
                        <td key={v} className="py-1.5 px-3 font-mono text-[11px] max-w-xs truncate">
                          {row[v] ?? '-'}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
