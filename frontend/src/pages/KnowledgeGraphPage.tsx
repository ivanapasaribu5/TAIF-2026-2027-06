import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import cytoscape from 'cytoscape';
import { Download, Maximize2, Play, RotateCcw, Search, ZoomIn, ZoomOut } from 'lucide-react';
import { api } from '../services/api';
import { EmptyState, ErrorBanner, LoadingSpinner, PageHeader } from '../components/UI';

const LAYER_META: Record<
  string,
  { label: string; color: string; border: string; bg: string; text: string; shapeLabel: string }
> = {
  visual: {
    label: 'Visual',
    color: '#1E3A5F',
    border: '#3B6396',
    bg: '#EEF4FA',
    text: '#1E3A5F',
    shapeLabel: 'Lingkaran',
  },
  cultural: {
    label: 'Budaya',
    color: '#2B7A72',
    border: '#49A39A',
    bg: '#EDF7F5',
    text: '#23645D',
    shapeLabel: 'Kotak Bulat',
  },
  linking: {
    label: 'Penghubung',
    color: '#B87D3B',
    border: '#D9A462',
    bg: '#FCF5EC',
    text: '#8F5E25',
    shapeLabel: 'Belah Ketupat',
  },
};

const HUB_TYPES = new Set(['UlosType', 'Design', 'FeatureProfile', 'CulturalClaim', 'CulturalSource']);

function truncateLabel(text: string, maxLen = 28): string {
  if (!text) return '';
  return text.length > maxLen ? `${text.slice(0, maxLen - 1)}…` : text;
}

export function KnowledgeGraphPage() {
  const cyContainerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const [layer, setLayer] = useState('all');
  const [nodeLimit, setNodeLimit] = useState(90);
  const [showEdgeLabels, setShowEdgeLabels] = useState(true);
  const [searchNode, setSearchNode] = useState('');
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [sparqlText, setSparqlText] = useState('');
  const [selectedCQ, setSelectedCQ] = useState('CQ1');

  const { data: graphData, isLoading, error } = useQuery({
    queryKey: ['kg-graph', layer, nodeLimit],
    queryFn: () => api.kgGraph(layer, 'all', nodeLimit),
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

  const layerCounts = useMemo(() => {
    if (graphData?.layer_counts) return graphData.layer_counts;
    const counts = { visual: 0, cultural: 0, linking: 0 };
    for (const n of graphData?.nodes || []) {
      const lyr = n?.data?.layer as keyof typeof counts;
      if (lyr && lyr in counts) counts[lyr] += 1;
    }
    return counts;
  }, [graphData]);

  useEffect(() => {
    if (!cyContainerRef.current || !graphData || graphData.node_count === 0) return;

    const preparedNodes = (graphData.nodes || []).map((n: any) => ({
      ...n,
      data: {
        ...n.data,
        displayLabel: truncateLabel(String(n.data?.label || n.data?.id || ''), 28),
        isHub: HUB_TYPES.has(String(n.data?.type || '')),
      },
    }));

    const cy = cytoscape({
      container: cyContainerRef.current,
      elements: [...preparedNodes, ...(graphData.edges || [])],
      minZoom: 0.25,
      maxZoom: 3.0,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            'background-color': (ele: any) => LAYER_META[ele.data('layer')]?.color || '#1E3A5F',
            shape: (ele: any) => {
              const lyr = ele.data('layer');
              if (lyr === 'linking') return 'diamond';
              if (lyr === 'cultural') return 'round-rectangle';
              return 'ellipse';
            },
            label: 'data(displayLabel)',
            color: '#1E293B',
            'font-size': (ele: any) => (ele.data('isHub') ? '12.5px' : '11px'),
            'font-weight': (ele: any) => (ele.data('isHub') ? 700 : 500),
            'font-family': 'Inter, system-ui, sans-serif',
            'text-valign': 'bottom',
            'text-halign': 'center',
            'text-margin-y': 7,
            'text-wrap': 'wrap',
            'text-max-width': '130px',
            'text-background-color': '#FFFFFF',
            'text-background-opacity': 0.92,
            'text-background-padding': '3px',
            'text-background-shape': 'roundrectangle',
            width: (ele: any) => {
              if (ele.data('type') === 'UlosType') return 54;
              if (ele.data('isHub')) return 44;
              return 34;
            },
            height: (ele: any) => {
              if (ele.data('type') === 'UlosType') return 54;
              if (ele.data('isHub')) return 44;
              return 34;
            },
            'border-width': 3,
            'border-color': '#FFFFFF',
            'overlay-padding': 6,
            'transition-property': 'opacity, width, height, border-color',
            'transition-duration': 180,
          } as any,
        },
        {
          selector: 'node:selected',
          style: {
            'border-width': 4,
            'border-color': '#C18B43',
            width: 56,
            height: 56,
            'font-size': '13px',
            'font-weight': 700,
            'z-index': 999,
          } as any,
        },
        {
          selector: 'edge',
          style: {
            width: (ele: any) => (ele.data('layer') === 'linking' ? 2.4 : 1.7),
            'line-color': (ele: any) => {
              const lyr = ele.data('layer');
              if (lyr === 'linking') return '#C8924C';
              if (lyr === 'cultural') return '#7AB5AE';
              return '#A8BDD1';
            },
            'line-style': (ele: any) => (ele.data('layer') === 'linking' ? 'solid' : 'solid'),
            'target-arrow-color': (ele: any) => {
              const lyr = ele.data('layer');
              if (lyr === 'linking') return '#B87D3B';
              if (lyr === 'cultural') return '#2B7A72';
              return '#4E7296';
            },
            'target-arrow-shape': 'triangle',
            'arrow-scale': 1.15,
            'curve-style': 'bezier',
            label: showEdgeLabels ? 'data(label)' : '',
            'font-size': '9.5px',
            'font-family': 'Inter, system-ui, sans-serif',
            color: '#526274',
            'text-rotation': 'autorotate',
            'text-background-color': '#FFFFFF',
            'text-background-opacity': 0.88,
            'text-background-padding': '2px',
            'text-background-shape': 'roundrectangle',
            'transition-property': 'opacity, line-color, width',
            'transition-duration': 180,
          } as any,
        },
        {
          selector: '.dimmed',
          style: {
            opacity: 0.18,
          },
        },
        {
          selector: '.highlighted',
          style: {
            opacity: 1,
            'z-index': 50,
          },
        },
      ],
      layout: {
        name: 'cose',
        animate: false,
        fit: true,
        padding: 48,
        nodeRepulsion: () => 22000,
        idealEdgeLength: () => 145,
        edgeElasticity: () => 120,
        gravity: 0.22,
        componentSpacing: 110,
        nodeOverlap: 24,
        numIter: 800,
      } as any,
    });

    const selectAndHighlight = (node: any) => {
      cy.elements().removeClass('highlighted dimmed');
      const neighborhood = node.closedNeighborhood();
      cy.elements().not(neighborhood).addClass('dimmed');
      neighborhood.addClass('highlighted');
      const connected = node.connectedEdges().map((e: any) => ({
        predicate: e.data('label'),
        source: e.source().data('label'),
        target: e.target().data('label'),
        layer: e.data('layer'),
      }));
      setSelectedNode({ ...node.data(), relationships: connected });
    };

    cy.on('tap', 'node', (evt) => {
      selectAndHighlight(evt.target);
    });

    cy.on('dbltap', 'node', (evt) => {
      cy.animate({ fit: { eles: evt.target.closedNeighborhood(), padding: 60 } }, { duration: 280 });
    });

    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass('highlighted dimmed');
        setSelectedNode(null);
      }
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [graphData, showEdgeLabels]);

  const handleSearchFocus = () => {
    if (!cyRef.current || !searchNode.trim()) return;
    const q = searchNode.toLowerCase();
    const match = cyRef.current
      .nodes()
      .filter(
        (n) =>
          String(n.data('label')).toLowerCase().includes(q) ||
          String(n.data('type')).toLowerCase().includes(q) ||
          String(n.data('id')).toLowerCase().includes(q)
      );
    if (match.length > 0) {
      const target = match[0];
      cyRef.current.elements().unselect().removeClass('highlighted dimmed');
      target.select();
      const neighborhood = target.closedNeighborhood();
      cyRef.current.elements().not(neighborhood).addClass('dimmed');
      neighborhood.addClass('highlighted');
      cyRef.current.animate({ fit: { eles: neighborhood, padding: 70 } }, { duration: 280 });
      const connected = target.connectedEdges().map((e: any) => ({
        predicate: e.data('label'),
        source: e.source().data('label'),
        target: e.target().data('label'),
        layer: e.data('layer'),
      }));
      setSelectedNode({ ...target.data(), relationships: connected });
    }
  };

  const handleResetView = () => {
    if (!cyRef.current) return;
    cyRef.current.elements().unselect().removeClass('highlighted dimmed');
    cyRef.current.animate({ fit: { eles: cyRef.current.elements(), padding: 48 } }, { duration: 250 });
    setSelectedNode(null);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Penjelajah Graf Pengetahuan"
        description="Visualisasi tiga lapisan RDF dari Oxigraph (Fitur Visual, Klaim Budaya, Penghubung) beserta inspeksi relasi dan penampil kueri SPARQL."
        actions={
          <>
            <a href="/api/kg/export?fmt=nquads" className="btn-outline">
              <Download className="w-4 h-4" /> Ekspor N-Quads
            </a>
            <a href="/api/kg/export?fmt=trig" className="btn-outline">
              <Download className="w-4 h-4" /> Ekspor TriG
            </a>
          </>
        }
      />

      {/* Filter & Controls */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {[
            ['all', 'Semua Lapisan'],
            ['visual', '1. Fitur Visual'],
            ['cultural', '2. Klaim Budaya'],
            ['linking', '3. Lapisan Penghubung'],
          ].map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => {
                setLayer(k);
                setSelectedNode(null);
              }}
              className={`px-3.5 py-2 rounded-lg border font-medium transition-colors ${
                layer === k
                  ? 'bg-[#233B59] text-white border-[#233B59] shadow-sm'
                  : 'bg-white text-[#263445] border-[#E7EBF0] hover:bg-[#F7F8FA]'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="search-box h-9 w-56 px-3">
            <Search className="w-3.5 h-3.5 text-[#788596] shrink-0" />
            <input
              type="text"
              className="text-xs"
              placeholder="Cari label atau tipe node..."
              value={searchNode}
              onChange={(e) => setSearchNode(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearchFocus()}
            />
          </div>

          <select
            aria-label="Batas jumlah node"
            value={nodeLimit}
            onChange={(e) => setNodeLimit(Number(e.target.value))}
            className="input-base h-9 py-1 px-2.5 text-xs w-32"
          >
            <option value={60}>60 node</option>
            <option value={90}>90 node</option>
            <option value={150}>150 node</option>
            <option value={220}>220 node</option>
          </select>

          <label className="inline-flex items-center gap-1.5 px-2.5 h-9 rounded-lg border border-[#E7EBF0] bg-white text-xs text-[#263445] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showEdgeLabels}
              onChange={(e) => setShowEdgeLabels(e.target.checked)}
              className="rounded border-[#C7D3DF] accent-[#233B59]"
            />
            <span>Label Relasi</span>
          </label>

          <div className="flex items-center gap-1">
            <button
              className="btn-outline p-2"
              onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 1.25)}
              title="Perbesar (Zoom In)"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              className="btn-outline p-2"
              onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 0.8)}
              title="Perkecil (Zoom Out)"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              className="btn-outline p-2"
              onClick={() => cyRef.current?.fit(undefined, 48)}
              title="Sesuaikan Layar (Fit)"
            >
              <Maximize2 className="w-4 h-4" />
            </button>
            <button
              className="btn-outline p-2"
              onClick={handleResetView}
              title="Reset Sorotan"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {error && <ErrorBanner message={(error as Error).message} />}

      {isLoading ? (
        <LoadingSpinner label="Memuat graf tiga lapisan dari Oxigraph..." />
      ) : !graphData || graphData.node_count === 0 ? (
        <EmptyState
          title="Graf Pengetahuan Oxigraph Masih Kosong"
          description="Ekstrak gambar atau impor klaim budaya dari Ulospedia agar graf tiga lapisan terisi setelah lolos validasi SHACL."
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          {/* Spacious Graph Canvas */}
          <div className="card xl:col-span-8 overflow-hidden flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[#E7EBF0] bg-[#FAFBFD] text-xs">
              <div className="text-[#546476]">
                Menampilkan <b className="text-[#263445]">{graphData.node_count}</b> node •{' '}
                <b className="text-[#263445]">{graphData.edge_count}</b> relasi
                <span className="hidden sm:inline text-[#788596]"> — klik node untuk sorot, klik ganda untuk fokus</span>
              </div>

              {/* Explicit Per-Layer Node Status Pills */}
              <div className="flex flex-wrap items-center gap-2">
                {(['visual', 'cultural', 'linking'] as const).map((key) => {
                  const meta = LAYER_META[key];
                  const count = layerCounts[key] ?? 0;
                  return (
                    <span
                      key={key}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-medium"
                      style={{
                        backgroundColor: meta.bg,
                        borderColor: `${meta.border}66`,
                        color: meta.text,
                      }}
                      title={`Bentuk node: ${meta.shapeLabel}`}
                    >
                      <span
                        className={`inline-block shrink-0 ${
                          key === 'linking'
                            ? 'w-2.5 h-2.5 rotate-45'
                            : key === 'cultural'
                              ? 'w-2.5 h-2.5 rounded-[3px]'
                              : 'w-2.5 h-2.5 rounded-full'
                        }`}
                        style={{ backgroundColor: meta.color }}
                      />
                      <span>{meta.label}:</span>
                      <b>{count}</b>
                    </span>
                  );
                })}
              </div>
            </div>

            <div
              ref={cyContainerRef}
              className="w-full h-[640px]"
              style={{
                backgroundColor: '#FAFBFD',
                backgroundImage: 'radial-gradient(#D8E1EB 1px, transparent 1px)',
                backgroundSize: '20px 20px',
              }}
            />
          </div>

          {/* Node Inspector Panel */}
          <div className="card xl:col-span-4 p-5 space-y-4 text-xs overflow-y-auto max-h-[696px]">
            <div className="flex items-center justify-between border-b border-[#E7EBF0] pb-3">
              <h3 className="text-sm font-semibold text-[#263445]">Inspeksi Node Terpilih</h3>
              {selectedNode && (
                <span
                  className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold capitalize"
                  style={{
                    backgroundColor: LAYER_META[selectedNode.layer]?.bg || '#EEF4FA',
                    color: LAYER_META[selectedNode.layer]?.text || '#1E3A5F',
                  }}
                >
                  {LAYER_META[selectedNode.layer]?.label || selectedNode.layer}
                </span>
              )}
            </div>

            {selectedNode ? (
              <div className="space-y-4">
                <div className="rounded-xl bg-[#FAFBFD] border border-[#E7EBF0] p-3.5 space-y-1.5">
                  <div className="text-[11px] text-[#788596]">Label</div>
                  <div className="text-sm font-semibold text-[#263445] leading-snug">{selectedNode.label}</div>
                  <div className="text-[11px] text-[#788596] pt-1">ID Entitas</div>
                  <div className="font-mono text-[11px] break-all text-[#233B59]">{selectedNode.id}</div>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <div className="rounded-lg border border-[#E7EBF0] p-2.5 bg-white">
                    <div className="text-[11px] text-[#788596]">Tipe Entitas</div>
                    <div className="font-semibold text-[#263445] mt-0.5">{selectedNode.type}</div>
                  </div>
                  <div className="rounded-lg border border-[#E7EBF0] p-2.5 bg-white">
                    <div className="text-[11px] text-[#788596]">Lapisan Graf</div>
                    <div className="font-semibold text-[#263445] capitalize mt-0.5">{selectedNode.layer}</div>
                  </div>
                </div>

                <div>
                  <div className="text-[11px] font-semibold text-[#546476] mb-1.5">Properti RDF</div>
                  {Object.keys(selectedNode.properties || {}).length > 0 ? (
                    <div className="rounded-xl border border-[#E7EBF0] divide-y divide-[#E7EBF0] overflow-hidden">
                      {Object.entries(selectedNode.properties).map(([k, v]) => (
                        <div key={k} className="px-3 py-2 bg-white">
                          <div className="font-mono text-[10px] text-[#788596]">{k}</div>
                          <div className="text-[11px] text-[#263445] break-words mt-0.5">{String(v)}</div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-[#788596] italic">Tidak ada properti literal pada node ini.</div>
                  )}
                </div>

                {selectedNode.relationships?.length > 0 && (
                  <div>
                    <div className="text-[11px] font-semibold text-[#546476] mb-1.5">
                      Relasi Terhubung ({selectedNode.relationships.length})
                    </div>
                    <ul className="space-y-1.5">
                      {selectedNode.relationships.slice(0, 20).map((r: any, i: number) => (
                        <li
                          key={i}
                          className="text-[11px] bg-[#FAFBFD] px-3 py-2 rounded-lg border border-[#E7EBF0] leading-relaxed"
                        >
                          <b className="text-[#263445]">{r.source}</b>{' '}
                          <span className="text-[#788596]">→</span>{' '}
                          <span className="font-mono text-[#2B7A72] font-medium">{r.predicate}</span>{' '}
                          <span className="text-[#788596]">→</span>{' '}
                          <b className="text-[#263445]">{r.target}</b>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-4 text-[#546476]">
                <p className="leading-relaxed">
                  Klik simpul mana saja pada graf untuk melihat ID Entitas, tipe entitas, properti RDF, dan seluruh relasi yang terhubung.
                </p>
                <div className="rounded-xl border border-[#E7EBF0] bg-[#FAFBFD] p-3.5 space-y-2">
                  <div className="text-[11px] font-semibold text-[#263445]">Panduan Bentuk &amp; Warna Lapisan</div>
                  <div className="space-y-1.5 text-[11px]">
                    <div className="flex items-center gap-2">
                      <span className="w-3 h-3 rounded-full bg-[#1E3A5F] inline-block shrink-0" />
                      <span><b>Visual (Lingkaran):</b> Desain, Profil Fitur, S1–S5, Palet, Lajur, Motif</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-3 h-3 rounded-[3px] bg-[#2B7A72] inline-block shrink-0" />
                      <span><b>Budaya (Kotak Bulat):</b> Klaim Budaya Ulospedia &amp; Sumber Literatur</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rotate-45 bg-[#B87D3B] inline-block shrink-0 ml-0.5" />
                      <span><b>Penghubung (Belah Ketupat):</b> Jenis Ulos penghubung Visual ↔ Budaya</span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SPARQL Query Viewer (CQ1-CQ9 & CB1-CB5) */}
      <div className="card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#263445]">Penampil Kueri Kompetensi SPARQL (CQ1–CQ9 &amp; CB1–CB5)</h3>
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
