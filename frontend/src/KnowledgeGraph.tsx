import { useState } from 'react';

export default function KnowledgeGraph() {
  const [building, setBuilding] = useState(false);
  const [built, setBuilt] = useState(false);

  const buildGraph = async () => {
    setBuilding(true);
    try {
      const res = await fetch('http://localhost:8000/api/graph/build', { method: 'POST' });
      if (res.ok) setBuilt(true);
    } catch (err) {
      console.error("Graph build failed", err);
    }
    setBuilding(false);
  };

  return (
    <div
      className="p-6 text-white h-full flex flex-col"
      style={{
        padding: '1.5rem',
        color: '#fff',
        height: '100%',
        minHeight: '600px',
        display: 'flex',
        flexDirection: 'column'
      }}
    >
      <div
        className="flex justify-between items-center mb-4"
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: '1rem'
        }}
      >
        <div>
          <h1 className="text-2xl font-bold" style={{ fontSize: '1.5rem', fontWeight: 700, margin: 0 }}>
            Knowledge Graph
          </h1>
          <p className="text-gray-400 text-sm" style={{ color: '#94a3b8', fontSize: '0.875rem', marginTop: '0.25rem' }}>
            Powered by Graphify
          </p>
        </div>
        <button 
          onClick={buildGraph} 
          disabled={building}
          className="bg-emerald-700 hover:bg-emerald-600 px-4 py-2 rounded font-medium disabled:opacity-50"
          style={{
            backgroundColor: building ? '#065f46' : '#047857',
            color: '#fff',
            padding: '0.55rem 1.15rem',
            borderRadius: '0.375rem',
            fontWeight: 500,
            cursor: building ? 'not-allowed' : 'pointer',
            opacity: building ? 0.6 : 1,
            border: 'none',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            transition: 'background-color 0.2s'
          }}
        >
          {building ? 'Building Graph...' : 'Rebuild Knowledge Graph'}
        </button>
      </div>
      
      <div
        className="flex-1 bg-[#1e1e2e] rounded-lg border border-gray-700 overflow-hidden"
        style={{
          flex: 1,
          backgroundColor: '#1e1e2e',
          borderRadius: '0.5rem',
          border: '1px solid #374151',
          overflow: 'hidden',
          minHeight: '520px'
        }}
      >
        <iframe 
          src="http://localhost:8000/api/graph/view" 
          className="w-full h-full border-none"
          style={{ width: '100%', height: '100%', border: 'none', minHeight: '520px', display: 'block' }}
          title="Graphify Visualization"
          key={built ? 'new' : 'old'}
        />
      </div>
    </div>
  );
}
