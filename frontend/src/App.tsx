import { useState, useEffect, useRef } from 'react';
import type { DragEvent, ChangeEvent } from 'react';
import LandingPage from './LandingPage';
import ParticleCanvas from './ParticleCanvas';
import ConfirmModal from './ConfirmModal';
import KnowledgeGraph from './KnowledgeGraph';

type Tab = 'overview' | 'inbox' | 'tasks' | 'cross-doc' | 'ask' | 'graph' | 'settings';

interface HealthData {
  status: string;
  timestamp: string;
  runtime: {
    platform: string;
    machine: string;
    python: string;
  };
  inference: {
    engine: string;
    detected_cli: boolean;
    engine_path: string | null;
    runtime_reachable: boolean;
    target_model: string;
    model_available: boolean;
    status: string;
    instructions: string | null;
  };
  ocr?: {
    available: boolean;
    engine: string;
    details: string;
    instructions?: string | null;
  };
}

interface ModelStatusData {
  runtime_reachable: boolean;
  base_url: string;
  target_model: string;
  model_available: boolean;
  installed_models: string[];
  details?: {
    parameter_size?: string;
    quantization_level?: string;
    context_length?: number;
    format?: string;
    family?: string;
  } | null;
  error?: string;
  instructions?: string | null;
}

interface DocumentItem {
  id: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  sha256_hash: string;
  page_count: number;
  char_count: number;
  processing_status: string;
  error_message: string | null;
  extracted_text?: string;
  created_at: string;
  updated_at: string;
}

interface DocumentDetail extends DocumentItem {
  extracted_text: string;
}

const isImageDoc = (fileType: string): boolean =>
  ['jpeg', 'jpg', 'png', 'webp', 'heic', 'heif'].includes((fileType || '').toLowerCase());

interface SystemTimeData {
  iso: string;
  timezone: string;
  local_date: string;
  formatted: string;
  display_time?: string;
  time_str?: string;
  date_str?: string;
}

interface CrossDocEvidence {
  document_id: string;
  document_filename?: string | null;
  quote: string;
  verified: boolean;
}

interface CrossDocFinding {
  id: string;
  title: string;
  category: 'related_documents' | 'amount_discrepancy' | 'deadline_conflict' | 'consolidated_summary' | 'standalone_observation';
  explanation: string;
  document_ids: string[];
  evidence: CrossDocEvidence[];
  confidence: 'high' | 'moderate' | 'uncertain';
  requires_review: boolean;
  suggested_action?: string | null;
}

interface CrossDocAnalysisData {
  id: string;
  document_ids: string[];
  document_count: number;
  relationship_status: 'related' | 'partially_related' | 'unrelated' | 'inconclusive';
  relationship_explanation: string;
  related_document_ids?: string[];
  unrelated_document_ids?: string[];
  summary: string;
  findings: CrossDocFinding[];
  individual_observations?: CrossDocFinding[];
  missing_information?: string | null;
  created_at: string;
  model_used: string;
  has_partial_data?: boolean;
  warning?: string | null;
}

interface AskSource {
  document_id: string;
  document_name: string;
  quote: string;
  context?: string | null;
  verified: boolean;
  is_authentic?: boolean;
  is_relevant?: boolean;
}

interface ProposedTaskChange {
  action_type: 'create' | 'update_deadline' | 'complete' | 'dismiss';
  task_id?: string | null;
  title?: string | null;
  deadline?: string | null;
  amount?: number | string | null;
  currency?: string | null;
  priority?: string | null;
  reason?: string | null;
}

interface AskMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  answer_status?: 'answered' | 'partially_answered' | 'insufficient_evidence' | 'needs_clarification';
  sources?: AskSource[];
  uncertainties?: string[];
  suggested_actions?: string[];
  proposed_task_changes?: ProposedTaskChange[];
  verified?: boolean;
  created_at: string;
  total_duration_ms?: number;
  retrieval_duration_ms?: number;
  early_return?: boolean;
  model_invoked?: boolean;
  model_duration_ms?: number | null;
}

interface ConversationItem {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

interface TaskItem {
  id: string;
  document_id: string | null;
  document_filename?: string | null;
  extraction_id: string | null;
  title: string;
  description: string | null;
  deadline: string | null;
  deadline_type: string;
  amount: string | null;
  priority: string;
  status: string;
  evidence_quote: string | null;
  evidence_verified: number;
  requires_review: number;
  notes: string | null;
  deadline_status?: 'overdue' | 'due_today' | 'upcoming' | 'completed' | 'dismissed' | 'needs_review';
  human_deadline_message?: string | null;
  is_overdue?: boolean;
  is_due_today?: boolean;
  is_upcoming?: boolean;
  days_remaining?: number | null;
  created_at: string;
  updated_at: string;
}

interface DailyBriefingData {
  headline: string;
  summary: string;
  total_pending_tasks: number;
  overdue_tasks_count?: number;
  due_today_tasks_count?: number;
  upcoming_tasks_count?: number;
  urgent_tasks_count: number;
  review_needed_count: number;
  completed_tasks_count: number;
  dismissed_tasks_count?: number;
  total_pending_amount: string | null;
  task_highlights: TaskItem[];
  generated_at: string;
}

export default function App() {
  const [view, setView] = useState<'landing' | 'workspace'>('landing');
  const [activeTab, setActiveTab] = useState<Tab>('overview');
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(false);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelStatusData | null>(null);
  const [systemTime, setSystemTime] = useState<SystemTimeData | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [checking, setChecking] = useState<boolean>(true);

  // Document Ingestion State
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState<boolean>(false);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [loadingDocDetail, setLoadingDocDetail] = useState<boolean>(false);
  const [deletingDocId, setDeletingDocId] = useState<string | null>(null);

  // Extraction State
  const [isExtracting, setIsExtracting] = useState<boolean>(false);
  const [extractionResult, setExtractionResult] = useState<{
    summary: string;
    tasks_created: number;
    duplicates_skipped: number;
    missing_information: string | null;
  } | null>(null);
  const [extractionError, setExtractionError] = useState<string | null>(null);

  // Tasks State
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [loadingTasks, setLoadingTasks] = useState<boolean>(false);
  const [taskFilter, setTaskFilter] = useState<string>('all');
  const [editingTask, setEditingTask] = useState<TaskItem | null>(null);
  const [isManualTaskModalOpen, setIsManualTaskModalOpen] = useState<boolean>(false);
  const [newTaskTitle, setNewTaskTitle] = useState<string>('');
  const [newTaskDeadline, setNewTaskDeadline] = useState<string>('');
  const [newTaskAmount, setNewTaskAmount] = useState<string>('');
  const [newTaskPriority, setNewTaskPriority] = useState<string>('medium');

  // Daily Briefing State
  const [briefing, setBriefing] = useState<DailyBriefingData | null>(null);
  const [loadingBriefing, setLoadingBriefing] = useState<boolean>(false);

  // Cross-Document Intelligence State
  const [selectedDocIdsForAnalysis, setSelectedDocIdsForAnalysis] = useState<string[]>([]);
  const [isAnalyzingCrossDoc, setIsAnalyzingCrossDoc] = useState<boolean>(false);
  const [crossDocResult, setCrossDocResult] = useState<CrossDocAnalysisData | null>(null);
  const [crossDocError, setCrossDocError] = useState<string | null>(null);
  const [pastAnalyses, setPastAnalyses] = useState<CrossDocAnalysisData[]>([]);
  const [loadingPastAnalyses, setLoadingPastAnalyses] = useState<boolean>(false);
  const [forceReanalysis, setForceReanalysis] = useState<boolean>(false);
  const [expandedFindingId, setExpandedFindingId] = useState<string | null>(null);
  const [findingCategoryFilter, setFindingCategoryFilter] = useState<string>('all');

  // Ask SlothOS State
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<AskMessage[]>([]);
  const [askQuestion, setAskQuestion] = useState<string>('');
  const [isAsking, setIsAsking] = useState<boolean>(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [askScope, setAskScope] = useState<'all' | 'selected'>('all');
  const [askSelectedDocIds, setAskSelectedDocIds] = useState<string[]>([]);
  const [appliedTaskChanges, setAppliedTaskChanges] = useState<Record<string, string>>({});
  const [loadingConversations, setLoadingConversations] = useState<boolean>(false);
  const [confirmModal, setConfirmModal] = useState<{
    isOpen: boolean;
    title: string;
    message: string;
    confirmLabel?: string;
    onConfirm: () => void;
  }>({
    isOpen: false,
    title: '',
    message: '',
    onConfirm: () => { },
  });

  const showConfirm = (opts: {
    title: string;
    message: string;
    confirmLabel?: string;
    onConfirm: () => void;
  }) => {
    setConfirmModal({
      isOpen: true,
      title: opts.title,
      message: opts.message,
      confirmLabel: opts.confirmLabel || 'Delete',
      onConfirm: () => {
        setConfirmModal((prev) => ({ ...prev, isOpen: false }));
        opts.onConfirm();
      },
    });
  };

  const closeConfirm = () => {
    setConfirmModal((prev) => ({ ...prev, isOpen: false }));
  };

  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatHistoryRef = useRef<HTMLDivElement>(null);

  const checkStatus = async () => {
    setChecking(true);
    setBackendError(null);
    try {
      const [healthRes, modelRes] = await Promise.all([
        fetch('http://localhost:8000/api/health'),
        fetch('http://localhost:8000/api/model/status?model=gemma2:2b')
      ]);

      if (!healthRes.ok) {
        throw new Error(`Health check returned HTTP ${healthRes.status}`);
      }
      const healthData: HealthData = await healthRes.json();
      setHealth(healthData);

      if (modelRes.ok) {
        const modelData: ModelStatusData = await modelRes.json();
        setModelStatus(modelData);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Backend unreachable';
      setBackendError(message);
      setHealth(null);
      setModelStatus(null);
    } finally {
      setChecking(false);
    }
  };

  const fetchDocuments = async () => {
    setLoadingDocs(true);
    try {
      const res = await fetch('http://localhost:8000/api/documents');
      if (res.ok) {
        const data = await res.json();
        setDocuments(data.documents || []);
      }
    } catch {
      // Backend offline
    } finally {
      setLoadingDocs(false);
    }
  };

  const fetchTasks = async () => {
    setLoadingTasks(true);
    try {
      const res = await fetch('http://localhost:8000/api/tasks');
      if (res.ok) {
        const data = await res.json();
        setTasks(data.tasks || []);
      }
    } catch {
      // Backend offline
    } finally {
      setLoadingTasks(false);
    }
  };

  const fetchSystemTime = async () => {
    try {
      const res = await fetch('http://localhost:8000/api/time');
      if (res.ok) {
        const data: SystemTimeData = await res.json();
        setSystemTime(data);
      }
    } catch {
      // Backend offline
    }
  };

  const fetchBriefing = async () => {
    setLoadingBriefing(true);
    try {
      const res = await fetch('http://localhost:8000/api/briefing');
      if (res.ok) {
        const data: DailyBriefingData = await res.json();
        setBriefing(data);
      }
    } catch {
      // Backend offline
    } finally {
      setLoadingBriefing(false);
    }
  };

  const fetchAnalyses = async () => {
    setLoadingPastAnalyses(true);
    try {
      const res = await fetch('http://localhost:8000/api/analyses/cross-document');
      if (res.ok) {
        const data = await res.json();
        setPastAnalyses(data.analyses || []);
      }
    } catch {
      // Backend offline
    } finally {
      setLoadingPastAnalyses(false);
    }
  };

  const handleRunCrossDocAnalysis = async () => {
    if (selectedDocIdsForAnalysis.length < 2) return;
    setIsAnalyzingCrossDoc(true);
    setCrossDocError(null);
    try {
      const res = await fetch('http://localhost:8000/api/analyses/cross-document', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          document_ids: selectedDocIdsForAnalysis,
          force_refresh: forceReanalysis,
          model: 'gemma2:2b'
        })
      });
      if (!res.ok) {
        const errJson = await res.json().catch(() => null);
        const detailMsg =
          errJson?.detail?.message ||
          errJson?.detail?.error ||
          `Analysis failed with HTTP ${res.status}`;
        throw new Error(detailMsg);
      }
      const data: CrossDocAnalysisData = await res.json();
      setCrossDocResult(data);
      fetchAnalyses();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Cross-document analysis failed';
      setCrossDocError(msg);
    } finally {
      setIsAnalyzingCrossDoc(false);
    }
  };

  const handleLoadPastAnalysis = async (analysisId: string) => {
    try {
      const res = await fetch(`http://localhost:8000/api/analyses/cross-document/${analysisId}`);
      if (res.ok) {
        const data: CrossDocAnalysisData = await res.json();
        setCrossDocResult(data);
        setSelectedDocIdsForAnalysis(data.document_ids);
      }
    } catch (err) {
      console.error('Failed to load analysis:', err);
    }
  };

  const handleDeleteAnalysis = (analysisId: string) => {
    showConfirm({
      title: 'Delete Analysis Record',
      message: 'Are you sure you want to delete this cross-document analysis record? This cannot be undone.',
      confirmLabel: 'Delete Analysis',
      onConfirm: async () => {
        try {
          const res = await fetch(`http://localhost:8000/api/analyses/cross-document/${analysisId}`, {
            method: 'DELETE'
          });
          if (res.ok) {
            setPastAnalyses((prev) => prev.filter((a) => a.id !== analysisId));
            if (crossDocResult?.id === analysisId) {
              setCrossDocResult(null);
            }
          }
        } catch (err) {
          console.error('Failed to delete analysis:', err);
        }
      },
    });
  };

  const fetchConversations = async () => {
    setLoadingConversations(true);
    try {
      const res = await fetch('http://localhost:8000/api/conversations');
      if (res.ok) {
        const data = await res.json();
        setConversations(data.conversations || []);
      }
    } catch {
      // Backend offline
    } finally {
      setLoadingConversations(false);
    }
  };

  const loadConversation = async (cid: string) => {
    setCurrentConversationId(cid);
    setAskError(null);
    try {
      const res = await fetch(`http://localhost:8000/api/conversations/${cid}`);
      if (res.ok) {
        const data = await res.json();
        setChatMessages(data.messages || []);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load conversation';
      setAskError(msg);
    }
  };

  const startNewConversation = () => {
    setCurrentConversationId(null);
    setChatMessages([]);
    setAskQuestion('');
    setAskError(null);
  };

  const deleteConversation = (cid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    showConfirm({
      title: 'Delete Conversation',
      message: 'Delete this conversation? Uploaded documents and saved tasks will NOT be affected.',
      confirmLabel: 'Delete Conversation',
      onConfirm: async () => {
        try {
          const res = await fetch(`http://localhost:8000/api/conversations/${cid}`, { method: 'DELETE' });
          if (res.ok) {
            setConversations((prev) => prev.filter((c) => c.id !== cid));
            if (currentConversationId === cid) {
              startNewConversation();
            }
          }
        } catch (err: unknown) {
          const msg = err instanceof Error ? err.message : 'Failed to delete';
          setAskError('Failed to delete conversation: ' + msg);
        }
      },
    });
  };

  const handleSendQuestion = async (presetQuestion?: string) => {
    const q = (presetQuestion || askQuestion).trim();
    if (!q || isAsking) return;

    setAskError(null);
    setIsAsking(true);
    if (!presetQuestion) setAskQuestion('');

    const tempUserMsg: AskMessage = {
      id: 'temp-' + Date.now(),
      conversation_id: currentConversationId || '',
      role: 'user',
      content: q,
      created_at: new Date().toISOString()
    };
    setChatMessages((prev) => [...prev, tempUserMsg]);

    try {
      interface AskPayload {
        question: string;
        conversation_id?: string;
        scope: string;
        selected_document_ids?: string[];
      }
      const payload: AskPayload = {
        question: q,
        conversation_id: currentConversationId || undefined,
        scope: askScope,
        selected_document_ids: askScope === 'selected' ? askSelectedDocIds : undefined
      };

      const res = await fetch('http://localhost:8000/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData?.detail?.message || errData?.detail?.error || `HTTP ${res.status}`);
      }

      const data = await res.json();
      setCurrentConversationId(data.conversation_id);

      const assistantMsg: AskMessage = {
        id: data.message_id,
        conversation_id: data.conversation_id,
        role: 'assistant',
        content: data.answer,
        answer_status: data.answer_status,
        sources: data.sources || [],
        uncertainties: data.uncertainties || [],
        suggested_actions: data.suggested_actions || [],
        proposed_task_changes: data.proposed_task_changes || [],
        verified: data.verified,
        created_at: data.created_at,
        total_duration_ms: data.total_duration_ms,
        retrieval_duration_ms: data.retrieval_duration_ms,
        early_return: data.early_return,
        model_invoked: data.model_invoked,
        model_duration_ms: data.model_duration_ms
      };

      setChatMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUserMsg.id),
        { ...tempUserMsg, conversation_id: data.conversation_id },
        assistantMsg
      ]);
      fetchConversations();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error communicating with Ask SlothOS';
      setAskError(msg);
      setChatMessages((prev) => prev.filter((m) => m.id !== tempUserMsg.id));
    } finally {
      setIsAsking(false);
    }
  };

  const handleApplyProposedTask = async (change: ProposedTaskChange, key: string) => {
    try {
      if (change.action_type === 'create') {
        const res = await fetch('http://localhost:8000/api/tasks', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: change.title,
            deadline: change.deadline || undefined,
            amount: change.amount != null ? String(change.amount) : undefined,
            priority: change.priority || 'medium',
            notes: change.reason ? `Proposed by Ask SlothOS: ${change.reason}` : undefined
          })
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        setAppliedTaskChanges((prev) => ({ ...prev, [key]: 'Task created successfully in Tasks tab.' }));
        fetchTasks();
      } else if (change.action_type === 'complete' && change.task_id) {
        const res = await fetch(`http://localhost:8000/api/tasks/${change.task_id}/complete`, { method: 'POST' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        setAppliedTaskChanges((prev) => ({ ...prev, [key]: 'Task marked as completed.' }));
        fetchTasks();
      } else if (change.action_type === 'update_deadline' && change.task_id) {
        const res = await fetch(`http://localhost:8000/api/tasks/${change.task_id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ deadline: change.deadline })
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        setAppliedTaskChanges((prev) => ({ ...prev, [key]: 'Task deadline updated.' }));
        fetchTasks();
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Operation failed';
      alert('Failed to apply task change: ' + msg);
    }
  };

  useEffect(() => {
    if (chatHistoryRef.current) {
      chatHistoryRef.current.scrollTop = chatHistoryRef.current.scrollHeight;
    }
  }, [chatMessages, isAsking]);

  useEffect(() => {
    checkStatus();
    fetchSystemTime();
    fetchDocuments();
    fetchTasks();
    fetchBriefing();
    fetchAnalyses();
    fetchConversations();

    // Periodically refresh authoritative system time (every 30s)
    const timer = setInterval(() => {
      fetchSystemTime();
    }, 30000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (activeTab === 'inbox') fetchDocuments();
    if (activeTab === 'tasks') {
      fetchTasks();
      fetchSystemTime();
    }
    if (activeTab === 'overview') {
      fetchBriefing();
      fetchSystemTime();
    }
    if (activeTab === 'cross-doc') {
      fetchDocuments();
      fetchAnalyses();
      fetchSystemTime();
    }
    if (activeTab === 'ask') {
      fetchDocuments();
      fetchConversations();
      fetchSystemTime();
    }
  }, [activeTab]);

  const handleFilesUpload = async (files: FileList | File[]) => {
    if (!files || files.length === 0) return;

    setIsUploading(true);
    setUploadProgress(null);
    setUploadError(null);
    setUploadSuccess(null);

    let successCount = 0;
    const errors: string[] = [];

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const isImg = /\.(jpe?g|png|webp|heic|heif)$/i.test(file.name);

      setUploadProgress(
        files.length > 1
          ? `Processing file ${i + 1} of ${files.length}: "${file.name}" (${isImg ? 'Running Local OCR...' : 'Extracting Text...'})`
          : isImg
            ? `Running on-device OCR on "${file.name}"...`
            : `Ingesting "${file.name}"...`
      );

      const formData = new FormData();
      formData.append('file', file);

      try {
        const res = await fetch('http://localhost:8000/api/documents/upload', {
          method: 'POST',
          body: formData
        });

        if (!res.ok) {
          const errJson = await res.json().catch(() => null);
          const detailMsg =
            errJson?.detail?.message ||
            errJson?.detail?.error ||
            `Upload failed with HTTP ${res.status}`;
          throw new Error(`${file.name}: ${detailMsg}`);
        }

        successCount++;
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : `${file.name}: Upload failed`;
        errors.push(msg);
      }
    }

    if (successCount > 0) {
      setUploadSuccess(`Successfully ingested ${successCount} document${successCount > 1 ? 's' : ''}.`);
      fetchDocuments();
    }
    if (errors.length > 0) {
      setUploadError(errors.join(' | '));
    }

    setIsUploading(false);
    setUploadProgress(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFilesUpload(e.dataTransfer.files);
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      handleFilesUpload(e.target.files);
    }
  };

  const viewDocumentDetail = async (docId: string) => {
    setLoadingDocDetail(true);
    setExtractionResult(null);
    setExtractionError(null);
    try {
      const res = await fetch(`http://localhost:8000/api/documents/${docId}`);
      if (res.ok) {
        const data: DocumentDetail = await res.json();
        setSelectedDoc(data);
      }
    } catch (err) {
      console.error('Failed to fetch document detail:', err);
    } finally {
      setLoadingDocDetail(false);
    }
  };

  const deleteDocument = (docId: string, filename: string) => {
    showConfirm({
      title: 'Delete Document',
      message: `Are you sure you want to delete "${filename}"? This will permanently delete the file from disk and remove its associated tasks.`,
      confirmLabel: 'Delete Document',
      onConfirm: async () => {
        setDeletingDocId(docId);
        try {
          const res = await fetch(`http://localhost:8000/api/documents/${docId}`, {
            method: 'DELETE'
          });
          if (res.ok) {
            setDocuments((prev) => prev.filter((d) => d.id !== docId));
            if (selectedDoc?.id === docId) {
              setSelectedDoc(null);
            }
            fetchTasks();
            fetchBriefing();
          }
        } catch (err) {
          console.error('Failed to delete document:', err);
        } finally {
          setDeletingDocId(null);
        }
      },
    });
  };

  const handleExtractActions = async (docId: string) => {
    setIsExtracting(true);
    setExtractionError(null);
    setExtractionResult(null);

    try {
      const res = await fetch(`http://localhost:8000/api/documents/${docId}/extract?model=gemma2:2b`, {
        method: 'POST'
      });

      if (!res.ok) {
        const errJson = await res.json().catch(() => null);
        const detailMsg =
          errJson?.detail?.message ||
          errJson?.detail?.error ||
          `Extraction failed with HTTP ${res.status}`;
        throw new Error(detailMsg);
      }

      const data = await res.json();
      setExtractionResult({
        summary: data.summary,
        tasks_created: data.tasks_created,
        duplicates_skipped: data.duplicates_skipped,
        missing_information: data.missing_information
      });
      fetchTasks();
      fetchBriefing();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Action extraction failed';
      setExtractionError(msg);
    } finally {
      setIsExtracting(false);
    }
  };

  const handleTaskAction = async (taskId: string, action: 'confirm' | 'complete' | 'dismiss' | 'delete') => {
    if (action === 'delete') {
      showConfirm({
        title: 'Delete Task',
        message: 'Are you sure you want to delete this task? This action cannot be undone.',
        confirmLabel: 'Delete Task',
        onConfirm: async () => {
          try {
            const res = await fetch(`http://localhost:8000/api/tasks/${taskId}`, { method: 'DELETE' });
            if (res.ok) {
              setTasks((prev) => prev.filter((t) => t.id !== taskId));
              fetchBriefing();
            }
          } catch (err) {
            console.error('Task delete failed:', err);
          }
        },
      });
      return;
    }

    try {
      const res = await fetch(`http://localhost:8000/api/tasks/${taskId}/${action}`, { method: 'POST' });
      if (res.ok) {
        const updated = await res.json();
        setTasks((prev) => prev.map((t) => (t.id === taskId ? updated : t)));
        fetchBriefing();
      }
    } catch (err) {
      console.error(`Task ${action} failed:`, err);
    }
  };

  const handleSaveEditTask = async () => {
    if (!editingTask) return;
    try {
      const res = await fetch(`http://localhost:8000/api/tasks/${editingTask.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: editingTask.title,
          description: editingTask.description,
          deadline: editingTask.deadline,
          deadline_type: editingTask.deadline_type,
          amount: editingTask.amount,
          priority: editingTask.priority,
          status: editingTask.status,
          notes: editingTask.notes
        })
      });
      if (res.ok) {
        const updated = await res.json();
        setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
        setEditingTask(null);
        fetchBriefing();
      }
    } catch (err) {
      console.error('Failed to update task:', err);
    }
  };

  const handleCreateManualTask = async () => {
    if (!newTaskTitle.trim()) return;
    try {
      const res = await fetch('http://localhost:8000/api/tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: newTaskTitle.trim(),
          deadline: newTaskDeadline.trim() || null,
          deadline_type: newTaskDeadline.trim() ? 'explicit' : 'none',
          amount: newTaskAmount.trim() || null,
          priority: newTaskPriority
        })
      });
      if (res.ok) {
        const created = await res.json();
        setTasks((prev) => [created, ...prev]);
        setIsManualTaskModalOpen(false);
        setNewTaskTitle('');
        setNewTaskDeadline('');
        setNewTaskAmount('');
        fetchBriefing();
      }
    } catch (err) {
      console.error('Failed to create manual task:', err);
    }
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const formatDate = (isoString: string): string => {
    try {
      const d = new Date(isoString);
      return d.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    } catch {
      return isoString;
    }
  };

  const renderChangeAmount = (amount?: number | string | null, currency?: string | null): string | null => {
    if (amount == null) return null;
    const str = String(amount).trim();
    if (/^[₹$€£]|^(?:Rs\.?|INR|USD|EUR|GBP)\b/i.test(str)) {
      return str;
    }
    const curr = currency || '$';
    return `${curr}${str}`;
  };

  const filteredTasks = tasks.filter((t) => {
    if (taskFilter === 'all') return true;
    if (taskFilter === 'overdue') return t.deadline_status === 'overdue';
    if (taskFilter === 'due_today') return t.deadline_status === 'due_today';
    if (taskFilter === 'pending') return t.status === 'pending';
    if (taskFilter === 'confirmed') return t.status === 'confirmed';
    if (taskFilter === 'completed') return t.status === 'completed';
    if (taskFilter === 'dismissed') return t.status === 'dismissed';
    return true;
  });

  // Show cinematic landing page until the user enters the workspace
  if (view === 'landing') {
    return <LandingPage onEnter={() => setView('workspace')} />;
  }

  return (
    <div className="app-container">
      {/* ─── AMBIENT WORKSPACE PARTICLE BACKGROUND ──────────────────────── */}
      <ParticleCanvas mode="ambient-only" particleCount={140} className="workspace-ambient-canvas" />

      {/* Header */}
      <header className="app-header">
        <div className="header-left">
          <button
            className="mobile-menu-btn"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label={sidebarOpen ? "Close navigation menu" : "Open navigation menu"}
            title="Toggle Menu"
          >
            {sidebarOpen ? '✕' : '☰'}
          </button>
          <div className="brand">
            <img
              src="/slothos-icon-sm.webp"
              alt="SlothOS emblem"
              className="brand-icon-img"
              width={34}
              height={34}
            />
            <div className="brand-info">
              <h1>SlothOS</h1>
              <div className="brand-tagline">Drop it. Forget it. It's handled.</div>
            </div>
          </div>
        </div>

        {/* Header Right: Home button + Status Indicators */}
        <div className="header-right">
          <button
            className="header-landing-btn"
            onClick={() => setView('landing')}
            aria-label="Return to SlothOS landing page"
            title="Back to home"
          >
            ← Home
          </button>

          {/* Status Indicators */}
          <div className="status-indicators" aria-label="System status">
            {health ? (
              <div className="badge" title="FastAPI Backend is online">
                <span className="dot dot-green"></span>
                Backend: Online
              </div>
            ) : (
              <div className="badge" title="Backend not reachable at http://localhost:8000">
                <span className="dot dot-red"></span>
                Backend: {checking ? 'Checking...' : 'Offline'}
              </div>
            )}

            {modelStatus?.model_available ? (
              <div className="badge" title="Gemma 2B is loaded and ready locally">
                <span className="dot dot-green"></span>
                Gemma 2B: Ready
              </div>
            ) : modelStatus?.runtime_reachable ? (
              <div className="badge" title="Ollama running but model missing">
                <span className="dot dot-amber"></span>
                Ollama: Model Missing
              </div>
            ) : (
              <div className="badge" title="Ollama runtime unreachable">
                <span className="dot dot-red"></span>
                Gemma: Offline
              </div>
            )}

            {health ? (
              systemTime ? (
                <div className="badge clock-badge" title={`Authoritative Backend Clock: ${systemTime.formatted}`}>
                  <span className="dot" style={{ background: 'var(--accent-teal)' }}></span>
                  <span className="clock-text">
                    {systemTime.display_time || `${systemTime.time_str || ''} ${systemTime.timezone} · ${systemTime.date_str || systemTime.local_date}`}
                  </span>
                </div>
              ) : (
                <div className="badge clock-badge" title="Syncing backend clock...">
                  <span className="dot dot-amber"></span>
                  Syncing clock...
                </div>
              )
            ) : (
              <div className="badge clock-badge error" title="Backend disconnected; clock offline">
                <span className="dot dot-red"></span>
                Clock: Offline
              </div>
            )}
          </div>
        </div>
      </header>


      {/* Main Application Layout with Left Sidebar */}
      <div className="app-layout">
        {/* Dedicated Left Sidebar */}
        <aside className={`app-sidebar ${sidebarOpen ? 'open' : ''}`} aria-label="Primary Navigation">
          <nav className="sidebar-nav">
            <button
              className={`sidebar-tab ${activeTab === 'overview' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('overview'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">📊</span>
                <span>Overview</span>
              </div>
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'inbox' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('inbox'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">📥</span>
                <span>Inbox</span>
              </div>
              {documents.length > 0 && <span className="sidebar-tab-count bg-gray-700 text-gray-300">{documents.length}</span>}
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'tasks' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('tasks'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">📋</span>
                <span>Tasks</span>
              </div>
              {tasks.filter((t) => t.status === 'pending' || t.status === 'confirmed').length > 0 && (
                <span className="sidebar-tab-count bg-gray-700 text-gray-300">
                  {tasks.filter((t) => t.status === 'pending' || t.status === 'confirmed').length}
                </span>
              )}
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'cross-doc' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('cross-doc'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">🔗</span>
                <span>Cross-Doc</span>
              </div>
              {pastAnalyses.length > 0 && <span className="sidebar-tab-count bg-gray-700 text-gray-300">{pastAnalyses.length}</span>}
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'ask' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('ask'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">💬</span>
                <span>Ask SlothOS</span>
              </div>
              {conversations.length > 0 && <span className="sidebar-tab-count bg-gray-700 text-gray-300">{conversations.length}</span>}
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'graph' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('graph'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">🕸️</span>
                <span>Knowledge Graph</span>
              </div>
            </button>

            <button
              className={`sidebar-tab ${activeTab === 'settings' ? 'active bg-white/10 text-white' : 'text-gray-400 hover:bg-white/5 hover:text-gray-200'}`}
              onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
            >
              <div className="sidebar-tab-content">
                <span className="sidebar-tab-icon">⚙️</span>
                <span>Settings</span>
              </div>
            </button>
          </nav>

          {/* Sloth Brand Footer Graphic */}
          <div className="sidebar-sloth-container mt-auto pt-8">
            <img
              src="/sloth_particles.jpg"
              alt="Sloth"
              className="w-full opacity-30 mt-auto pt-8 mix-blend-screen"
            />
          </div>
        </aside>

        {/* Mobile Sidebar Overlay Backdrop */}
        {sidebarOpen && (
          <div
            className="sidebar-backdrop"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
        )}

        {/* Main Content Area */}
        <main className="main-content">
          {activeTab === 'overview' && (
            <div className="tab-pane">
              {/* Real Evidence-Backed Daily Briefing */}
              <div className="briefing-card">
                <div className="briefing-card-header">
                  <div className="briefing-card-main">
                    <div className="card-title" style={{ justifyContent: 'space-between', marginBottom: '0.75rem' }}>
                      <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <span>🌅</span> Daily Life-Admin Briefing
                      </span>
                      <button
                        className="btn-secondary"
                        onClick={fetchBriefing}
                        disabled={loadingBriefing}
                      >
                        {loadingBriefing ? 'Synthesizing...' : 'Refresh Briefing'}
                      </button>
                    </div>

                    <div className="briefing-headline">
                      {briefing?.headline || 'No active obligations pending.'}
                    </div>

                    <div className="briefing-summary">
                      {briefing?.summary || 'Upload your bills, notices, and contracts in the Inbox to extract actionable tasks.'}
                    </div>
                  </div>

                  <div className="briefing-brand-badge" aria-hidden="true">
                    <img
                      src="/slothos-logo-transparent-sm.webp"
                      alt="SlothOS brand graphic"
                      className="briefing-brand-img"
                      width={96}
                      height={80}
                    />
                  </div>
                </div>

                {briefing && (
                  <div className="briefing-stats-grid">
                    <div className="briefing-stat-card stat-pending-tasks">
                      <div className="briefing-stat-header">
                        <span className="stat-indicator-dot" />
                        <span className="briefing-stat-lbl">Pending Tasks</span>
                      </div>
                      <div className="briefing-stat-val">
                        {briefing.total_pending_tasks}
                      </div>
                    </div>

                    {(briefing.overdue_tasks_count ?? 0) > 0 && (
                      <div className="briefing-stat-card stat-overdue">
                        <div className="briefing-stat-header">
                          <span className="stat-indicator-dot" />
                          <span className="briefing-stat-lbl">Overdue</span>
                        </div>
                        <div className="briefing-stat-val">
                          {briefing.overdue_tasks_count}
                        </div>
                      </div>
                    )}

                    {(briefing.due_today_tasks_count ?? 0) > 0 && (
                      <div className="briefing-stat-card stat-due-today">
                        <div className="briefing-stat-header">
                          <span className="stat-indicator-dot" />
                          <span className="briefing-stat-lbl">Due Today</span>
                        </div>
                        <div className="briefing-stat-val">
                          {briefing.due_today_tasks_count}
                        </div>
                      </div>
                    )}

                    <div className="briefing-stat-card stat-urgent">
                      <div className="briefing-stat-header">
                        <span className="stat-indicator-dot" />
                        <span className="briefing-stat-lbl">High Priority</span>
                      </div>
                      <div className="briefing-stat-val">
                        {briefing.urgent_tasks_count}
                      </div>
                    </div>

                    <div className="briefing-stat-card stat-review">
                      <div className="briefing-stat-header">
                        <span className="stat-indicator-dot" />
                        <span className="briefing-stat-lbl">Needs Review</span>
                      </div>
                      <div className="briefing-stat-val">
                        {briefing.review_needed_count}
                      </div>
                    </div>

                    <div className="briefing-stat-card stat-amount">
                      <div className="briefing-stat-header">
                        <span className="stat-indicator-dot" />
                        <span className="briefing-stat-lbl">Pending Amount</span>
                      </div>
                      <div className="briefing-stat-val">
                        {briefing.total_pending_amount || (tasks.some(t => t.amount && /₹|rs|inr/i.test(String(t.amount))) || documents.some(d => /₹|rs|inr/i.test(d.extracted_text || '')) ? '₹0.00' : '$0.00')}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Local Workspace Status Card */}
              <div className="card workspace-status-card">
                <div className="card-title">Local Workspace Status</div>
                <div className="card-desc">
                  Everything runs privately on your device. Here is an overview of your local assistant's readiness and library.
                </div>

                <div className="workspace-status-grid">
                  <div className="workspace-status-item">
                    <div className="status-item-label">Local AI Engine</div>
                    <div className="status-item-value">
                      {modelStatus?.model_available ? (
                        <span className="status-pill status-ready">
                          <span className="dot dot-green" /> Gemma 2B Ready
                        </span>
                      ) : modelStatus?.runtime_reachable ? (
                        <span className="status-pill status-warning">
                          <span className="dot dot-amber" /> Model Not Loaded
                        </span>
                      ) : (
                        <span className="status-pill status-error">
                          <span className="dot dot-red" /> Local AI Offline
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="workspace-status-item">
                    <div className="status-item-label">Document Library</div>
                    <div className="status-item-value">
                      <span className="status-count-bold">{documents.length}</span>
                      <span className="status-item-sub">
                        {documents.length === 1 ? 'document stored' : 'documents stored'}
                      </span>
                    </div>
                  </div>

                  <div className="workspace-status-item">
                    <div className="status-item-label">Active Tasks</div>
                    <div className="status-item-value">
                      <span className="status-count-bold">
                        {tasks.filter((t) => t.status !== 'completed' && t.status !== 'dismissed').length}
                      </span>
                      <span className="status-item-sub">
                        pending review or action
                      </span>
                    </div>
                  </div>

                  <div className="workspace-status-item">
                    <div className="status-item-label">On-Device Processing</div>
                    <div className="status-item-value">
                      {health?.ocr?.available ? (
                        <span className="status-pill status-ready">
                          <span className="dot dot-green" /> Vision & OCR Active
                        </span>
                      ) : (
                        <span className="status-pill status-neutral">
                          Text native only
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {!health && backendError && (
                  <div className="notice-box error" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Local Backend Offline:</strong> {backendError}. Ensure the SlothOS backend is running at http://localhost:8000.
                    </div>
                  </div>
                )}

                {!modelStatus?.runtime_reachable && (
                  <div className="notice-box error" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Local AI Service Offline:</strong> Launch Ollama on your Mac to enable on-device extraction and document Q&A.
                    </div>
                  </div>
                )}

                <div style={{ marginTop: '1.25rem' }}>
                  <button className="btn-secondary" onClick={checkStatus} disabled={checking}>
                    {checking ? 'Checking...' : 'Re-check Status'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'inbox' && (
            <div className="tab-pane">
              {/* Upload Zone Card */}
              <div className="card">
                <div className="card-title">Document Ingestion Dropzone</div>
                <div className="card-desc">
                  Upload your life-admin documents (bills, contracts, notices, receipts).
                  Text is extracted locally and stored on your device with SHA-256 deduplication.
                </div>

                {/* Drag & Drop Area */}
                <div
                  className={`dropzone ${isDragging ? 'dragging' : ''}`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <div className="dropzone-icon">📄 📸</div>
                  <div className="dropzone-title">
                    {isUploading
                      ? (uploadProgress || 'Ingesting and Extracting Locally...')
                      : 'Drop PDF, Text, or Photo (JPG, PNG, WebP, HEIC) here, or click to browse'}
                  </div>
                  <div className="dropzone-sub">
                    Supported formats: PDF (.pdf), Plain Text (.txt), Photos (JPG, PNG, WebP, HEIC/HEIF) · Max 10 MB per file
                  </div>
                  <input
                    type="file"
                    ref={fileInputRef}
                    style={{ display: 'none' }}
                    multiple
                    accept=".pdf,.txt,.jpg,.jpeg,.png,.webp,.heic,.heif,image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,text/plain"
                    onChange={handleFileChange}
                  />
                </div>

                {uploadError && (
                  <div className="notice-box error" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Upload Error:</strong> {uploadError}
                    </div>
                  </div>
                )}

                {uploadSuccess && (
                  <div className="notice-box success" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Success:</strong> {uploadSuccess}
                    </div>
                  </div>
                )}
              </div>

              {/* Document Library Card */}
              <div className="card">
                <div className="card-title" style={{ justifyContent: 'space-between' }}>
                  <span>Local Document Library ({documents.length})</span>
                  <button
                    className="btn-secondary"
                    onClick={fetchDocuments}
                    disabled={loadingDocs}
                  >
                    {loadingDocs ? 'Refreshing...' : 'Refresh'}
                  </button>
                </div>

                {documents.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '3rem 1rem', color: 'var(--text-muted)' }}>
                    No documents in your inbox yet. Drop a PDF or text file above to begin.
                  </div>
                ) : (
                  <div className="doc-list">
                    {documents.map((doc) => (
                      <div key={doc.id} className="doc-item">
                        <div className="doc-main-info">
                          {isImageDoc(doc.file_type) ? (
                            <div className="doc-thumb-wrapper">
                              <img
                                src={`http://localhost:8000/api/documents/${doc.id}/file?preview=true`}
                                alt={doc.original_filename}
                                className="doc-thumbnail"
                                onError={(e) => {
                                  e.currentTarget.style.display = 'none';
                                }}
                              />
                              <div className="doc-type-icon doc-type-img">{doc.file_type}</div>
                            </div>
                          ) : (
                            <div className={`doc-type-icon ${doc.file_type === 'pdf' ? 'doc-type-pdf' : 'doc-type-txt'}`}>
                              {doc.file_type}
                            </div>
                          )}
                          <div>
                            <div className="doc-filename">{doc.original_filename}</div>
                            <div className="doc-meta">
                              <span>{formatFileSize(doc.file_size)}</span>
                              <span>•</span>
                              <span>{isImageDoc(doc.file_type) ? 'Photo Document (OCR)' : `${doc.page_count} page${doc.page_count === 1 ? '' : 's'}`}</span>
                              <span>•</span>
                              <span>{doc.char_count.toLocaleString()} chars</span>
                              <span>•</span>
                              <span>{formatDate(doc.created_at)}</span>
                            </div>
                          </div>
                        </div>

                        <div className="doc-actions">
                          <button
                            className="btn-secondary"
                            onClick={() => viewDocumentDetail(doc.id)}
                            disabled={loadingDocDetail}
                          >
                            View & Extract
                          </button>
                          <button
                            className="btn-danger"
                            onClick={() => deleteDocument(doc.id, doc.original_filename)}
                            disabled={deletingDocId === doc.id}
                          >
                            {deletingDocId === doc.id ? 'Deleting...' : 'Delete'}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'tasks' && (
            <div className="tab-pane">
              <div className="card">
                <div className="card-title" style={{ justifyContent: 'space-between' }}>
                  <span>Actionable Tasks & Deadlines</span>
                  <button
                    className="btn-primary"
                    onClick={() => setIsManualTaskModalOpen(true)}
                  >
                    + Add Manual Task
                  </button>
                </div>
                <div className="card-desc">
                  Review, confirm, and complete actions extracted by Gemma from your documents.
                  Uncertain deadlines or unsupported claims are visibly flagged for review.
                </div>

                {/* Filtering Toolbar */}
                <div className="tasks-toolbar" style={{ marginTop: '1.25rem' }}>
                  <div className="filter-group">
                    <button
                      className={`filter-btn ${taskFilter === 'all' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('all')}
                    >
                      All ({tasks.length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'overdue' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('overdue')}
                    >
                      Overdue ({tasks.filter((t) => t.deadline_status === 'overdue').length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'due_today' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('due_today')}
                    >
                      Due Today ({tasks.filter((t) => t.deadline_status === 'due_today').length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'pending' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('pending')}
                    >
                      Pending Review ({tasks.filter((t) => t.status === 'pending').length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'confirmed' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('confirmed')}
                    >
                      Confirmed ({tasks.filter((t) => t.status === 'confirmed').length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'completed' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('completed')}
                    >
                      Completed ({tasks.filter((t) => t.status === 'completed').length})
                    </button>
                    <button
                      className={`filter-btn ${taskFilter === 'dismissed' ? 'active' : ''}`}
                      onClick={() => setTaskFilter('dismissed')}
                    >
                      Dismissed ({tasks.filter((t) => t.status === 'dismissed').length})
                    </button>
                  </div>

                  <button className="btn-secondary" onClick={fetchTasks} disabled={loadingTasks}>
                    {loadingTasks ? 'Refreshing...' : 'Refresh'}
                  </button>
                </div>

                {/* Tasks List */}
                {filteredTasks.length === 0 ? (
                  <div style={{ textAlign: 'center', padding: '3rem 1rem', color: 'var(--text-muted)' }}>
                    No tasks found in this view. Ingest a document and click "Extract Actions with Gemma".
                  </div>
                ) : (
                  <div className="tasks-grid">
                    {filteredTasks.map((t) => (
                      <div
                        key={t.id}
                        className={`task-card ${t.requires_review ? 'review-needed' : ''} ${t.status === 'completed' ? 'completed' : ''} ${t.deadline_status === 'overdue' && t.status !== 'completed' ? 'overdue' : ''} ${t.deadline_status === 'due_today' && t.status !== 'completed' ? 'due-today' : ''}`}
                      >
                        <div className="task-card-header">
                          <div>
                            <div className={`task-title ${t.status === 'completed' ? 'done' : ''}`}>
                              {t.title}
                            </div>
                          </div>

                          <div className="task-badges">
                            <span className={`pill-badge priority-${t.priority}`}>
                              {t.priority}
                            </span>
                            {t.deadline_status && t.status !== 'completed' && t.status !== 'dismissed' && (
                              <span className={`pill-badge status-${t.deadline_status}`}>
                                {t.deadline_status === 'overdue' && '⚠ Overdue'}
                                {t.deadline_status === 'due_today' && '⏳ Due Today'}
                                {t.deadline_status === 'upcoming' && '🗓 Upcoming'}
                                {t.deadline_status === 'needs_review' && '❓ Needs Review'}
                              </span>
                            )}
                            <span className={`pill-badge status-${t.status}`}>
                              {t.status === 'pending' ? 'Needs Review' : t.status}
                            </span>
                            {t.amount && (
                              <span className="pill-badge" style={{ background: 'rgba(20, 184, 166, 0.15)', color: '#2dd4bf', border: '1px solid rgba(20, 184, 166, 0.3)' }}>
                                {t.amount}
                              </span>
                            )}
                          </div>
                        </div>

                        {t.description && <div className="task-desc">{t.description}</div>}

                        <div className="task-meta-bar">
                          {t.deadline ? (
                            <div>
                              📅 <strong>{t.deadline}</strong>
                              {t.deadline_type === 'ambiguous' && (
                                <span style={{ color: 'var(--accent-gold)', marginLeft: '0.4rem', fontSize: '0.72rem' }}>
                                  (Ambiguous - Review Required)
                                </span>
                              )}
                            </div>
                          ) : (
                            <div>📅 No deadline specified</div>
                          )}

                          {t.document_filename && (
                            <div>
                              📄 From: <em>{t.document_filename}</em>
                            </div>
                          )}
                        </div>

                        {/* Dynamic Human-readable Deadline Message */}
                        {t.human_deadline_message && (
                          <div
                            className={`deadline-message ${t.deadline_status === 'overdue'
                              ? 'overdue'
                              : t.deadline_status === 'due_today'
                                ? 'due-today'
                                : t.deadline_status === 'needs_review'
                                  ? 'review'
                                  : 'upcoming'
                              }`}
                            style={{ marginBottom: '0.65rem' }}
                          >
                            {t.deadline_status === 'overdue' ? '⚠ ' : t.deadline_status === 'due_today' ? '⏳ ' : 'ℹ '}
                            {t.human_deadline_message}
                          </div>
                        )}

                        {/* Evidence Quotation Block */}
                        {t.evidence_quote && (
                          <div className="task-evidence">
                            <div className="task-evidence-quote">"{t.evidence_quote}"</div>
                            {t.evidence_verified ? (
                              <div className="evidence-tag-verified">
                                {/\.(jpe?g|png|webp|heic|heif)$/i.test(t.document_filename || '')
                                  ? '✓ Quoted claim verified in OCR text (review original photo)'
                                  : '✓ Quoted claim verified in document text'}
                              </div>
                            ) : (
                              <div className="evidence-tag-unsupported">⚠ Unsupported claim: quotation could not be verified verbatim</div>
                            )}
                          </div>
                        )}

                        {/* Uncertainty / Notes */}
                        {t.notes && <div className="task-notes">{t.notes}</div>}

                        {/* Action Buttons */}
                        <div className="task-action-row">
                          {t.status === 'pending' && (
                            <button
                              className="btn-success"
                              onClick={() => handleTaskAction(t.id, 'confirm')}
                            >
                              Confirm Task
                            </button>
                          )}

                          {t.status !== 'completed' && t.status !== 'dismissed' && (
                            <button
                              className="btn-secondary"
                              onClick={() => handleTaskAction(t.id, 'complete')}
                            >
                              Mark Done
                            </button>
                          )}

                          <button
                            className="btn-secondary"
                            onClick={() => setEditingTask(t)}
                          >
                            Edit
                          </button>

                          {t.status !== 'dismissed' && (
                            <button
                              className="btn-secondary"
                              onClick={() => handleTaskAction(t.id, 'dismiss')}
                            >
                              Dismiss
                            </button>
                          )}

                          <button
                            className="btn-danger"
                            onClick={() => handleTaskAction(t.id, 'delete')}
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'cross-doc' && (
            <div className="tab-pane">
              {/* Document Selection Card */}
              <div className="card">
                <div className="card-title" style={{ justifyContent: 'space-between' }}>
                  <span>Cross-Document Intelligence</span>
                  <span className="pill-badge" style={{ background: 'rgba(139, 92, 246, 0.15)', color: '#c4b5fd' }}>
                    Local Gemma Multi-Doc
                  </span>
                </div>
                <div className="card-desc">
                  Select two or more uploaded documents to discover shared obligations, verify payment receipts against invoices, spot amount discrepancies, and catch conflicting deadlines using local Gemma.
                </div>

                {documents.length < 2 ? (
                  <div className="notice-box info" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Need more documents:</strong> Please upload at least 2 documents in the Inbox to run cross-document analysis.
                    </div>
                  </div>
                ) : (
                  <>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1.25rem', flexWrap: 'wrap', gap: '0.75rem' }}>
                      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                        <button
                          className="btn-secondary"
                          onClick={() => setSelectedDocIdsForAnalysis(documents.map((d) => d.id).slice(0, 8))}
                          style={{ padding: '0.3rem 0.65rem', fontSize: '0.78rem' }}
                        >
                          Select All (Max 8)
                        </button>
                        <button
                          className="btn-secondary"
                          onClick={() => setSelectedDocIdsForAnalysis(documents.map((d) => d.id).slice(0, 2))}
                          style={{ padding: '0.3rem 0.65rem', fontSize: '0.78rem' }}
                        >
                          Select First 2
                        </button>
                        <button
                          className="btn-secondary"
                          onClick={() => setSelectedDocIdsForAnalysis([])}
                          style={{ padding: '0.3rem 0.65rem', fontSize: '0.78rem' }}
                        >
                          Clear
                        </button>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
                        <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.78rem', color: 'var(--text-secondary)', cursor: 'pointer' }}>
                          <input
                            type="checkbox"
                            checked={forceReanalysis}
                            onChange={(e) => setForceReanalysis(e.target.checked)}
                            style={{ accentColor: 'var(--accent-violet)' }}
                          />
                          Force re-analysis (bypass cache)
                        </label>
                        <span className="pill-badge" style={{ background: selectedDocIdsForAnalysis.length >= 2 ? 'rgba(20, 184, 166, 0.15)' : 'rgba(245, 158, 11, 0.15)', color: selectedDocIdsForAnalysis.length >= 2 ? '#2dd4bf' : '#fbbf24' }}>
                          Selected: {selectedDocIdsForAnalysis.length} document{selectedDocIdsForAnalysis.length === 1 ? '' : 's'} (Min 2, Max 8)
                        </span>
                      </div>
                    </div>

                    {/* Document Grid */}
                    <div className="doc-selection-grid">
                      {documents.map((doc) => {
                        const isSelected = selectedDocIdsForAnalysis.includes(doc.id);
                        return (
                          <div
                            key={doc.id}
                            className={`doc-selection-item ${isSelected ? 'selected' : ''}`}
                            onClick={() => {
                              if (isSelected) {
                                setSelectedDocIdsForAnalysis((prev) => prev.filter((id) => id !== doc.id));
                              } else {
                                if (selectedDocIdsForAnalysis.length >= 8) {
                                  alert('Maximum 8 documents can be selected for analysis to protect model context.');
                                  return;
                                }
                                setSelectedDocIdsForAnalysis((prev) => [...prev, doc.id]);
                              }
                            }}
                          >
                            <input
                              type="checkbox"
                              checked={isSelected}
                              className="doc-select-checkbox"
                              onChange={() => { }} // Controlled by wrapper div
                            />
                            <div className="doc-select-info">
                              <div className="doc-select-name" title={doc.original_filename}>
                                {doc.original_filename}
                              </div>
                              <div className="doc-select-meta">
                                {doc.file_type.toUpperCase()} · {formatFileSize(doc.file_size)} · {doc.char_count.toLocaleString()} chars
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Action Row */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginTop: '1rem' }}>
                      <button
                        className="btn-primary"
                        onClick={handleRunCrossDocAnalysis}
                        disabled={selectedDocIdsForAnalysis.length < 2 || isAnalyzingCrossDoc || !modelStatus?.model_available}
                      >
                        {isAnalyzingCrossDoc
                          ? 'Analyzing Documents & Verifying Evidence...'
                          : `⚡ Analyze ${selectedDocIdsForAnalysis.length} Documents Together`}
                      </button>
                      {!modelStatus?.model_available && (
                        <span style={{ fontSize: '0.75rem', color: 'var(--accent-gold)' }}>
                          (Requires local Gemma 2B running via Ollama)
                        </span>
                      )}
                    </div>
                  </>
                )}

                {crossDocError && (
                  <div className="notice-box error" style={{ marginTop: '1rem' }}>
                    <div>
                      <strong>Analysis Error:</strong> {crossDocError}
                    </div>
                  </div>
                )}
              </div>

              {/* Analysis Results View */}
              {crossDocResult && (
                <div className="card" style={{ marginTop: '1.25rem' }}>
                  <div className="card-title" style={{ justifyContent: 'space-between' }}>
                    <span>Analysis Results ({crossDocResult.document_count} Documents)</span>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      {formatDate(crossDocResult.created_at)} · {crossDocResult.model_used}
                    </span>
                  </div>

                  {/* Relationship Status Gate Banner */}
                  <div className={`relationship-gate-banner rel-status-${crossDocResult.relationship_status || 'inconclusive'}`}>
                    <div className="rel-banner-header">
                      <span className={`rel-badge rel-${crossDocResult.relationship_status || 'inconclusive'}`}>
                        {crossDocResult.relationship_status === 'related' && '✓ Related documents'}
                        {crossDocResult.relationship_status === 'partially_related' && '⚡ Partially related'}
                        {crossDocResult.relationship_status === 'unrelated' && '✕ No meaningful relationship found'}
                        {(!crossDocResult.relationship_status || crossDocResult.relationship_status === 'inconclusive') && '? Relationship inconclusive'}
                      </span>
                      {crossDocResult.relationship_status === 'unrelated' && (
                        <button
                          className="btn-secondary"
                          style={{ fontSize: '0.74rem', padding: '0.2rem 0.65rem' }}
                          onClick={() => {
                            setSelectedDocIdsForAnalysis([]);
                            setCrossDocResult(null);
                          }}
                        >
                          Select Different Documents
                        </button>
                      )}
                    </div>
                    <div className="rel-banner-explanation">
                      {crossDocResult.relationship_explanation || crossDocResult.summary}
                    </div>
                  </div>

                  {crossDocResult.warning && (
                    <div className="notice-box warning" style={{ marginTop: '0.75rem' }}>
                      <div>
                        <strong>Notice:</strong> {crossDocResult.warning}
                      </div>
                    </div>
                  )}

                  {crossDocResult.relationship_status !== 'unrelated' && (
                    <div className="briefing-summary" style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
                      <strong>Consolidated Summary:</strong> {crossDocResult.summary}
                    </div>
                  )}

                  {crossDocResult.missing_information && (
                    <div className="notice-box info" style={{ marginBottom: '1.25rem' }}>
                      <div>
                        <strong>Missing Information Noted:</strong> {crossDocResult.missing_information}
                      </div>
                    </div>
                  )}

                  {/* Filter findings by category (Suppress misleading counts when unrelated) */}
                  {crossDocResult.relationship_status !== 'unrelated' && (
                    <div className="tasks-toolbar" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
                      <div className="filter-group">
                        <button
                          className={`filter-btn ${findingCategoryFilter === 'all' ? 'active' : ''}`}
                          onClick={() => setFindingCategoryFilter('all')}
                        >
                          All Findings ({crossDocResult.findings.length})
                        </button>
                        <button
                          className={`filter-btn ${findingCategoryFilter === 'related_documents' ? 'active' : ''}`}
                          onClick={() => setFindingCategoryFilter('related_documents')}
                        >
                          Related Documents ({crossDocResult.findings.filter((f) => f.category === 'related_documents').length})
                        </button>
                        <button
                          className={`filter-btn ${findingCategoryFilter === 'amount_discrepancy' ? 'active' : ''}`}
                          onClick={() => setFindingCategoryFilter('amount_discrepancy')}
                        >
                          Payment & Amounts ({crossDocResult.findings.filter((f) => f.category === 'amount_discrepancy').length})
                        </button>
                        <button
                          className={`filter-btn ${findingCategoryFilter === 'deadline_conflict' ? 'active' : ''}`}
                          onClick={() => setFindingCategoryFilter('deadline_conflict')}
                        >
                          Deadline Conflicts ({crossDocResult.findings.filter((f) => f.category === 'deadline_conflict').length})
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Findings Cards */}
                  {crossDocResult.findings.filter((f) => findingCategoryFilter === 'all' || f.category === findingCategoryFilter).length === 0 ? (
                    crossDocResult.relationship_status !== 'unrelated' ? (
                      <div style={{ textAlign: 'center', padding: '2rem 1rem', color: 'var(--text-muted)' }}>
                        No findings in this category.
                      </div>
                    ) : null
                  ) : (
                    <div>
                      {crossDocResult.findings
                        .filter((f) => findingCategoryFilter === 'all' || f.category === findingCategoryFilter)
                        .map((finding) => {
                          const isExpanded = expandedFindingId === finding.id;
                          const categoryClass =
                            finding.category === 'related_documents'
                              ? 'cat-related'
                              : finding.category === 'amount_discrepancy'
                                ? 'cat-amount'
                                : finding.category === 'deadline_conflict'
                                  ? 'cat-deadline'
                                  : 'cat-summary';

                          const categoryLabel =
                            finding.category === 'related_documents'
                              ? 'Related Documents'
                              : finding.category === 'amount_discrepancy'
                                ? 'Payment / Discrepancy'
                                : finding.category === 'deadline_conflict'
                                  ? 'Deadline Conflict'
                                  : 'Consolidated Summary';

                          return (
                            <div
                              key={finding.id}
                              className={`finding-card ${finding.requires_review ? 'review-needed' : ''}`}
                            >
                              <div className="finding-header">
                                <div>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem', flexWrap: 'wrap' }}>
                                    <span className={`finding-category-badge ${categoryClass}`}>
                                      {categoryLabel}
                                    </span>
                                    {finding.requires_review && (
                                      <span className="pill-badge status-review">
                                        ⚠ Review Needed
                                      </span>
                                    )}
                                    <span className="pill-badge" style={{ background: 'rgba(255, 255, 255, 0.06)', color: 'var(--text-secondary)' }}>
                                      {finding.confidence} confidence
                                    </span>
                                  </div>
                                  <div className="finding-title">{finding.title}</div>
                                </div>
                                {finding.evidence.length > 0 && (
                                  <button
                                    className="btn-secondary"
                                    style={{ padding: '0.2rem 0.6rem', fontSize: '0.74rem', whiteSpace: 'nowrap' }}
                                    onClick={() => setExpandedFindingId(isExpanded ? null : finding.id)}
                                  >
                                    {isExpanded ? 'Hide Evidence ▲' : `Inspect Evidence (${finding.evidence.length}) ▼`}
                                  </button>
                                )}
                              </div>

                              <div className="finding-explanation">{finding.explanation}</div>

                              {finding.suggested_action && (
                                <div className="finding-action-box">
                                  <strong>👉 Recommended Action:</strong> {finding.suggested_action}
                                </div>
                              )}

                              {/* Evidence Quotations (Expandable) */}
                              {finding.evidence.length > 0 && isExpanded && (
                                <div style={{ marginTop: '0.75rem' }}>
                                  <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
                                    Source Evidence Quotations ({finding.evidence.length}):
                                  </div>
                                  <div className="finding-evidence-list">
                                    {finding.evidence.map((ev, idx) => (
                                      <div key={idx} className="finding-evidence-item">
                                        <div className="finding-evidence-meta">
                                          <span>📄 Source: <strong>{ev.document_filename || ev.document_id}</strong></span>
                                          {ev.verified ? (
                                            <span className="evidence-tag-verified">✓ Verified in source document</span>
                                          ) : (
                                            <span className="evidence-tag-unsupported">⚠ Unverified quote</span>
                                          )}
                                        </div>
                                        <div style={{ fontStyle: 'italic', color: '#cbd5e1', marginBottom: '0.4rem' }}>
                                          "{ev.quote}"
                                        </div>
                                        <button
                                          className="btn-secondary"
                                          style={{ padding: '0.2rem 0.5rem', fontSize: '0.7rem' }}
                                          onClick={() => viewDocumentDetail(ev.document_id)}
                                        >
                                          Open Source Document ↗
                                        </button>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          );
                        })}
                    </div>
                  )}

                  {/* Standalone Individual Document Observations */}
                  {crossDocResult.individual_observations && crossDocResult.individual_observations.length > 0 && (
                    <div className="individual-observations-section">
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.85rem' }}>
                        <div style={{ fontSize: '0.9rem', fontWeight: 600, color: 'var(--text-primary)' }}>
                          Individual Document Observations ({crossDocResult.individual_observations.length})
                        </div>
                        <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                          Standalone facts not compared cross-document
                        </span>
                      </div>

                      {crossDocResult.individual_observations.map((obs) => {
                        const isExpanded = expandedFindingId === obs.id;
                        return (
                          <div key={obs.id} className="finding-card individual-obs-card">
                            <div className="finding-header">
                              <div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem', flexWrap: 'wrap' }}>
                                  <span className="finding-category-badge cat-observation">
                                    Document Observation
                                  </span>
                                  <span className="pill-badge" style={{ background: 'rgba(255, 255, 255, 0.06)', color: 'var(--text-secondary)' }}>
                                    {obs.confidence} confidence
                                  </span>
                                </div>
                                <div className="finding-title">{obs.title}</div>
                              </div>
                              {obs.evidence.length > 0 && (
                                <button
                                  className="btn-secondary"
                                  style={{ padding: '0.2rem 0.6rem', fontSize: '0.74rem', whiteSpace: 'nowrap' }}
                                  onClick={() => setExpandedFindingId(isExpanded ? null : obs.id)}
                                >
                                  {isExpanded ? 'Hide Evidence ▲' : `Inspect Evidence (${obs.evidence.length}) ▼`}
                                </button>
                              )}
                            </div>

                            <div className="finding-explanation">{obs.explanation}</div>

                            {obs.suggested_action && (
                              <div className="finding-action-box">
                                <strong>👉 Recommended Action:</strong> {obs.suggested_action}
                              </div>
                            )}

                            {obs.evidence.length > 0 && isExpanded && (
                              <div style={{ marginTop: '0.75rem' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
                                  Source Evidence Quotations ({obs.evidence.length}):
                                </div>
                                <div className="finding-evidence-list">
                                  {obs.evidence.map((ev, idx) => (
                                    <div key={idx} className="finding-evidence-item">
                                      <div className="finding-evidence-meta">
                                        <span>📄 Source: <strong>{ev.document_filename || ev.document_id}</strong></span>
                                        {ev.verified ? (
                                          <span className="evidence-tag-verified">✓ Verified in source document</span>
                                        ) : (
                                          <span className="evidence-tag-unsupported">⚠ Unverified quote</span>
                                        )}
                                      </div>
                                      <div style={{ fontStyle: 'italic', color: '#cbd5e1', marginBottom: '0.4rem' }}>
                                        "{ev.quote}"
                                      </div>
                                      <button
                                        className="btn-secondary"
                                        style={{ padding: '0.2rem 0.5rem', fontSize: '0.7rem' }}
                                        onClick={() => viewDocumentDetail(ev.document_id)}
                                      >
                                        Open Source Document ↗
                                      </button>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {/* Past Analyses Drawer / List */}
              {pastAnalyses.length > 0 && (
                <div className="card" style={{ marginTop: '1.25rem' }}>
                  <div className="card-title" style={{ justifyContent: 'space-between' }}>
                    <span>Recent Multi-Document Analyses ({pastAnalyses.length})</span>
                    <button
                      className="btn-secondary"
                      onClick={fetchAnalyses}
                      disabled={loadingPastAnalyses}
                      style={{ padding: '0.25rem 0.6rem', fontSize: '0.75rem' }}
                    >
                      {loadingPastAnalyses ? 'Refreshing...' : 'Refresh'}
                    </button>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginTop: '1rem' }}>
                    {pastAnalyses.map((pa) => (
                      <div
                        key={pa.id}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          background: '#090b10',
                          border: '1px solid var(--border-subtle)',
                          borderRadius: '6px',
                          padding: '0.75rem 1rem',
                          gap: '1rem'
                        }}
                      >
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ fontSize: '0.85rem', fontWeight: 500, color: 'var(--text-primary)', marginBottom: '0.25rem' }}>
                            {pa.summary}
                          </div>
                          <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                            {formatDate(pa.created_at)} · {pa.document_ids.length} documents analyzed · {pa.model_used}
                            {pa.has_partial_data && <span style={{ color: 'var(--accent-gold)', marginLeft: '0.5rem' }}>(Incomplete / Partial)</span>}
                          </div>
                        </div>
                        <div style={{ display: 'flex', gap: '0.5rem' }}>
                          <button
                            className="btn-secondary"
                            onClick={() => handleLoadPastAnalysis(pa.id)}
                            style={{ padding: '0.3rem 0.65rem', fontSize: '0.75rem' }}
                          >
                            View Insights
                          </button>
                          <button
                            className="btn-danger"
                            onClick={() => handleDeleteAnalysis(pa.id)}
                            style={{ padding: '0.3rem 0.65rem', fontSize: '0.75rem' }}
                          >
                            Delete
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {activeTab === 'ask' && (
            <div className="tab-pane">
              <div className="ask-view-layout">
                {/* Left Sidebar: Conversations History */}
                <aside className="ask-sidebar">
                  <button
                    className="btn btn-primary"
                    onClick={startNewConversation}
                    style={{ width: '100%', justifyContent: 'center', gap: '0.5rem' }}
                  >
                    <span>+</span> New Conversation
                  </button>

                  <div className="card" style={{ padding: '0.75rem', flex: 1, display: 'flex', flexDirection: 'column', gap: '0.5rem', maxHeight: '550px', overflowY: 'auto' }}>
                    <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', padding: '0.25rem 0.5rem' }}>
                      Past Conversations ({conversations.length})
                    </div>
                    {loadingConversations && (
                      <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', padding: '0.5rem' }}>Loading conversations...</div>
                    )}
                    {!loadingConversations && conversations.length === 0 && (
                      <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', padding: '0.5rem', fontStyle: 'italic' }}>
                        No past conversations yet.
                      </div>
                    )}
                    {conversations.map((c) => (
                      <div
                        key={c.id}
                        className={`ask-conv-item ${currentConversationId === c.id ? 'active' : ''}`}
                        onClick={() => loadConversation(c.id)}
                      >
                        <div style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {c.title || 'Untitled Chat'}
                          <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
                            {c.message_count} {c.message_count === 1 ? 'message' : 'messages'}
                          </div>
                        </div>
                        <button
                          className="btn-icon"
                          title="Delete conversation"
                          onClick={(e) => deleteConversation(c.id, e)}
                          style={{ fontSize: '0.85rem', opacity: 0.7, padding: '0.2rem' }}
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                </aside>

                {/* Main Chat Area */}
                <section className="ask-main-chat">
                  {/* Header & Controls */}
                  <div className="ask-header">
                    <div>
                      <h2 style={{ fontSize: '1.25rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        Ask SlothOS <span style={{ fontSize: '0.85rem', fontWeight: 500, color: 'var(--text-muted)' }}>Evidence-Grounded Assistant</span>
                      </h2>
                    </div>
                    <div className="ask-privacy-badge">
                      <span>🔒</span> 100% Local Intelligence (gemma2:2b)
                    </div>
                  </div>

                  {/* Scope Selection */}
                  <div className="ask-scope-container">
                    <div className="ask-scope-controls">
                      <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)' }}>Scope:</span>
                      <button
                        className={`ask-scope-btn ${askScope === 'all' ? 'active' : ''}`}
                        onClick={() => setAskScope('all')}
                      >
                        Full Local Library ({documents.length} docs)
                      </button>
                      <button
                        className={`ask-scope-btn ${askScope === 'selected' ? 'active' : ''}`}
                        onClick={() => setAskScope('selected')}
                      >
                        Selected Documents ({askSelectedDocIds.length})
                      </button>
                    </div>

                    {askScope === 'selected' && (
                      <div className="ask-doc-selector-chips">
                        {documents.length === 0 && (
                          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>No documents uploaded yet.</span>
                        )}
                        {documents.map((doc) => {
                          const isSelected = askSelectedDocIds.includes(doc.id);
                          return (
                            <button
                              key={doc.id}
                              className={`ask-doc-chip ${isSelected ? 'selected' : ''}`}
                              onClick={() => {
                                if (isSelected) {
                                  setAskSelectedDocIds((prev) => prev.filter((id) => id !== doc.id));
                                } else {
                                  if (askSelectedDocIds.length >= 8) {
                                    alert('Maximum 8 documents can be selected for a question.');
                                    return;
                                  }
                                  setAskSelectedDocIds((prev) => [...prev, doc.id]);
                                }
                              }}
                            >
                              <span>{isSelected ? '✓' : '+'}</span>
                              <span style={{ maxWidth: '140px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                {doc.original_filename}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Chat History Container */}
                  <div className="ask-chat-history" ref={chatHistoryRef}>
                    {chatMessages.length === 0 ? (
                      <div className="ask-empty-welcome">
                        <div className="ask-welcome-avatar">
                          <img src="/slothos-icon-sm.webp" alt="SlothOS mascot" width={48} height={48} />
                        </div>
                        <h3 className="ask-welcome-title">Ask SlothOS About Your Documents</h3>
                        <p className="ask-welcome-desc">
                          Type any question below to search across your local document library.
                          SlothOS retrieves relevant passages, quotes verified evidence from your files,
                          and highlights upcoming deadlines or action items — completely on-device.
                        </p>
                        <div className="ask-welcome-features">
                          <div className="ask-feature-pill">
                            <span className="ask-pill-icon">🔍</span>
                            <span>Evidence-Grounded Answers</span>
                          </div>
                          <div className="ask-feature-pill">
                            <span className="ask-pill-icon">📜</span>
                            <span>Verbatim Source Quotations</span>
                          </div>
                          <div className="ask-feature-pill">
                            <span className="ask-pill-icon">🔒</span>
                            <span>100% On-Device & Private</span>
                          </div>
                        </div>
                        <div className="ask-welcome-hint">
                          💡 Tip: Select specific documents above to focus your search, or leave blank to search across all documents.
                        </div>
                      </div>
                    ) : (
                      chatMessages.map((msg, mIdx) => (
                        <div key={msg.id || mIdx} className={`ask-msg-bubble ${msg.role}`}>
                          <div className="ask-msg-header">
                            <div className="ask-msg-author">
                              {msg.role === 'user' ? (
                                <span>👤 You</span>
                              ) : (
                                <>
                                  <img src="/slothos-icon-sm.webp" alt="Sloth" width={18} height={18} style={{ borderRadius: '4px' }} />
                                  <span>SlothOS Assistant</span>
                                </>
                              )}
                            </div>
                            {msg.role === 'assistant' && msg.answer_status && (
                              <span className={`ask-status-badge status-${msg.answer_status}`}>
                                {msg.answer_status === 'answered' && '✓ Answered'}
                                {msg.answer_status === 'partially_answered' && '⚡ Partially Answered'}
                                {msg.answer_status === 'insufficient_evidence' && '✕ Insufficient Evidence'}
                                {msg.answer_status === 'needs_clarification' && '? Needs Clarification'}
                              </span>
                            )}
                          </div>

                          <div className="ask-msg-text">{msg.content}</div>

                          {/* Uncertainties */}
                          {msg.uncertainties && msg.uncertainties.length > 0 && (
                            <div className="ask-uncertainties-box">
                              <div style={{ fontWeight: 700, fontSize: '0.78rem' }}>⚠️ Missing Information & Uncertainties:</div>
                              <ul style={{ paddingLeft: '1.2rem', margin: 0 }}>
                                {msg.uncertainties.map((u, i) => (
                                  <li key={i}>{u}</li>
                                ))}
                              </ul>
                            </div>
                          )}

                          {/* Verified Sources & Quotations */}
                          {msg.sources && msg.sources.length > 0 && (
                            <div className="ask-sources-box">
                              <div className="ask-sources-title">Supporting Evidence & Quotations:</div>
                              {msg.sources.map((s, sIdx) => (
                                <div key={sIdx} className="ask-source-item">
                                  <div className="ask-source-header">
                                    <div className="ask-source-name">📄 {s.document_name}</div>
                                    <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                                      <span className={`ask-quote-badge ${s.verified ? 'verified' : (s.is_authentic ? 'warning' : 'unverified')}`}>
                                        {s.verified ? '✓ Verified quote' : (s.is_authentic ? '⚠ Authentic (unverified claim)' : '⚠ Unverified quote')}
                                      </span>
                                      <button
                                        className="btn btn-secondary"
                                        style={{ padding: '0.15rem 0.5rem', fontSize: '0.72rem' }}
                                        onClick={() => viewDocumentDetail(s.document_id)}
                                      >
                                        View Document
                                      </button>
                                    </div>
                                  </div>
                                  <div className="ask-source-quote">&ldquo;{s.quote}&rdquo;</div>
                                  {s.context && (
                                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{s.context}</div>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}

                          {/* Suggested Actions */}
                          {msg.suggested_actions && msg.suggested_actions.length > 0 && (
                            <div className="ask-actions-box">
                              {msg.suggested_actions.map((act, aIdx) => (
                                <span key={aIdx} className="ask-action-pill">
                                  💡 {act}
                                </span>
                              ))}
                            </div>
                          )}

                          {/* Proposed Task Changes (Require Explicit User Confirmation) */}
                          {msg.proposed_task_changes && msg.proposed_task_changes.length > 0 && (
                            <div style={{ marginTop: '0.5rem' }}>
                              {msg.proposed_task_changes.map((change, cIdx) => {
                                const key = `${msg.id}_${cIdx}`;
                                const appliedStatus = appliedTaskChanges[key];
                                return (
                                  <div key={cIdx} className="ask-proposed-card">
                                    <div className="ask-proposed-header">
                                      <div className="ask-proposed-title">
                                        📋 Proposed Action: {change.action_type === 'create' ? 'Create New Task' : change.action_type}
                                      </div>
                                      <span style={{ fontSize: '0.7rem', color: 'var(--accent-gold)', textTransform: 'uppercase', fontWeight: 700 }}>
                                        Requires Confirmation
                                      </span>
                                    </div>
                                    <div className="ask-proposed-details">
                                      {change.title && <div><strong>Title:</strong> {change.title}</div>}
                                      {change.deadline && <div><strong>Deadline:</strong> {change.deadline}</div>}
                                      {change.amount != null && <div><strong>Amount:</strong> {renderChangeAmount(change.amount, change.currency)}</div>}
                                      {change.reason && <div><strong>Reason:</strong> {change.reason}</div>}
                                    </div>
                                    {appliedStatus ? (
                                      <div style={{ color: 'var(--accent-teal)', fontSize: '0.8rem', fontWeight: 600 }}>
                                        ✓ {appliedStatus}
                                      </div>
                                    ) : (
                                      <div className="ask-proposed-btn-row">
                                        <button
                                          className="btn btn-primary"
                                          style={{ fontSize: '0.78rem', padding: '0.35rem 0.8rem' }}
                                          onClick={() => handleApplyProposedTask(change, key)}
                                        >
                                          Confirm & Apply Task
                                        </button>
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          )}

                          {/* Audit & Latency Breakdown */}
                          {msg.total_duration_ms != null && (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', marginTop: '0.6rem', fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                              <span>
                                ⚡ {msg.total_duration_ms < 1000 ? `${msg.total_duration_ms.toFixed(0)}ms` : `${(msg.total_duration_ms / 1000).toFixed(2)}s`}
                              </span>
                              {msg.retrieval_duration_ms != null && (
                                <span>• retrieval: {msg.retrieval_duration_ms.toFixed(1)}ms</span>
                              )}
                              {msg.model_invoked ? (
                                <span style={{ color: 'var(--accent-teal)' }}>
                                  • local Gemma ({msg.model_duration_ms ? `${(msg.model_duration_ms / 1000).toFixed(2)}s` : 'inferred'})
                                </span>
                              ) : (
                                <span style={{ color: 'var(--accent-gold)' }}>
                                  • deterministic early return
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      ))
                    )}

                    {isAsking && (
                      <div className="ask-msg-bubble assistant">
                        <div className="ask-msg-header">
                          <div className="ask-msg-author">
                            <img src="/slothos-icon-sm.webp" alt="Sloth" width={18} height={18} style={{ borderRadius: '4px' }} />
                            <span>SlothOS Assistant</span>
                          </div>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>
                          <span className="dot dot-amber" style={{ animation: 'pulse 1s infinite' }}></span>
                          Gemma is reasoning locally over your documents...
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Error Banner */}
                  {askError && (
                    <div className="banner banner-error" style={{ margin: 0, padding: '0.75rem 1rem' }}>
                      <strong>Ask SlothOS Error:</strong> {askError}
                    </div>
                  )}

                  {/* Input Area */}
                  <div className="ask-input-box">
                    <textarea
                      className="ask-textarea"
                      placeholder="Ask a question about your documents, deadlines, or bills... (Enter to send, Shift+Enter for new line)"
                      value={askQuestion}
                      onChange={(e) => setAskQuestion(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault();
                          handleSendQuestion();
                        }
                      }}
                      rows={2}
                      disabled={isAsking}
                    />
                    <div className="ask-input-footer">
                      <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                        Local inference with Gemma 2. Document contents are strictly private.
                      </span>
                      <button
                        className="btn btn-primary"
                        onClick={() => handleSendQuestion()}
                        disabled={isAsking || !askQuestion.trim()}
                        style={{ padding: '0.45rem 1.1rem', gap: '0.4rem' }}
                      >
                        {isAsking ? 'Thinking...' : 'Send Question →'}
                      </button>
                    </div>
                  </div>
                </section>
              </div>
            </div>
          )}

          {activeTab === 'settings' && (
            <div className="tab-pane">
              {/* About SlothOS Brand Section */}
              <div className="card brand-about-card">
                <div className="brand-about-layout">
                  <img
                    src="/slothos-logo-sm.webp"
                    alt="SlothOS Logo"
                    className="brand-about-logo"
                    width={110}
                    height={110}
                  />
                  <div className="brand-about-content">
                    <div className="card-title" style={{ marginBottom: '0.2rem' }}>About SlothOS</div>
                    <div className="brand-about-tagline">Drop it. Forget it. It's handled.</div>
                    <p className="card-desc" style={{ marginTop: '0.45rem', marginBottom: '0.75rem', lineHeight: '1.6' }}>
                      SlothOS is a local-first, privacy-respecting AI life-admin assistant built for Hacktoberfest Week 3 &quot;Slow and Steady&quot;.
                      All document ingestion, text extraction, local OCR, and action reasoning run 100% on your device using open-weight Gemma models via Ollama.
                    </p>
                    <div className="brand-pill-row">
                      <span className="brand-pill">100% Local Inference</span>
                      <span className="brand-pill">Zero Cloud Telemetry</span>
                      <span className="brand-pill">Evidence-Verified</span>
                      <span className="brand-pill">Offline-Ready</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="card">
                <div className="card-title">Settings & Model Configuration</div>
                <div className="card-desc">
                  Local model parameters and privacy controls for SlothOS.
                </div>
                <div className="audit-grid" style={{ marginTop: '1rem' }}>
                  <div className="audit-item">
                    <div className="audit-label">Active Model Engine</div>
                    <div className="audit-value">
                      {modelStatus?.target_model || 'gemma2:2b'}
                    </div>
                  </div>
                  <div className="audit-item">
                    <div className="audit-label">Extraction Pipeline</div>
                    <div className="audit-value">Local Ollama (JSON Mode)</div>
                  </div>
                  <div className="audit-item">
                    <div className="audit-label">Document Ingestion</div>
                    <div className="audit-value">Local pypdf / SQLite</div>
                  </div>
                  <div className="audit-item">
                    <div className="audit-label">Privacy Guarantee</div>
                    <div className="audit-value" style={{ color: 'var(--accent-teal)' }}>
                      Strictly Local (Zero cloud telemetry)
                    </div>
                  </div>
                </div>

                {modelStatus?.installed_models && modelStatus.installed_models.length > 0 && (
                  <div style={{ marginTop: '1rem', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                    <strong>Installed Local Models:</strong> {modelStatus.installed_models.join(', ')}
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'graph' && (
            <div className="tab-pane" style={{ height: 'calc(100vh - 120px)' }}>
              <KnowledgeGraph />
            </div>
          )}
        </main>
      </div>

      {/* Document Detail Viewer & Extraction Modal */}
      {selectedDoc && (
        <div className="modal-overlay" onClick={() => setSelectedDoc(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title">{selectedDoc.original_filename}</div>
              <button
                className="btn-secondary"
                onClick={() => setSelectedDoc(null)}
                style={{ padding: '0.25rem 0.6rem' }}
              >
                ✕
              </button>
            </div>

            <div className="modal-body">
              <div className="modal-meta-bar">
                <div>Type: <strong>{selectedDoc.file_type.toUpperCase()}</strong></div>
                <div>Size: <strong>{formatFileSize(selectedDoc.file_size)}</strong></div>
                <div>{isImageDoc(selectedDoc.file_type) ? 'Format: Photo (OCR)' : `Pages: ${selectedDoc.page_count}`}</div>
                <div>Chars: <strong>{selectedDoc.char_count.toLocaleString()}</strong></div>
                <div>SHA-256: <code>{selectedDoc.sha256_hash.slice(0, 10)}...</code></div>
              </div>

              {/* Image Preview for Photo Documents */}
              {isImageDoc(selectedDoc.file_type) && (
                <div className="modal-img-section">
                  <div className="modal-section-title">
                    <span>Original Uploaded Photo Document</span>
                    <a
                      href={`http://localhost:8000/api/documents/${selectedDoc.id}/file`}
                      target="_blank"
                      rel="noreferrer"
                      className="doc-view-link"
                    >
                      Open Full Resolution ↗
                    </a>
                  </div>
                  <div className="modal-img-container">
                    <img
                      src={`http://localhost:8000/api/documents/${selectedDoc.id}/file?preview=true`}
                      alt={selectedDoc.original_filename}
                      className="modal-preview-img"
                    />
                  </div>
                  <div className="notice-box info" style={{ marginTop: '0.75rem', marginBottom: '1rem' }}>
                    <div>
                      <strong>📷 On-Device Local OCR:</strong> Text below was extracted locally on your Apple Silicon device using zero-cloud local OCR. Review extracted text before triggering Gemma. Note that OCR may occasionally misread digits or characters on angled or low-contrast photos.
                    </div>
                  </div>
                </div>
              )}

              {/* Extraction Trigger Button */}
              <div style={{ marginBottom: '1.25rem', display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                <button
                  className="btn-primary"
                  onClick={() => handleExtractActions(selectedDoc.id)}
                  disabled={isExtracting || !modelStatus?.model_available}
                >
                  {isExtracting ? 'Gemma 2 Extracting Actions & Verifying...' : '⚡ Extract Actions with Gemma'}
                </button>
                {!modelStatus?.model_available && (
                  <span style={{ fontSize: '0.75rem', color: 'var(--accent-gold)' }}>
                    (Ollama gemma2:2b must be running locally)
                  </span>
                )}
              </div>

              {extractionError && (
                <div className="notice-box error" style={{ marginBottom: '1rem' }}>
                  <div><strong>Extraction Error:</strong> {extractionError}</div>
                </div>
              )}

              {extractionResult && (
                <div className="notice-box success" style={{ marginBottom: '1rem', flexDirection: 'column', gap: '0.4rem' }}>
                  <div><strong>Gemma Summary:</strong> {extractionResult.summary}</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--accent-teal)' }}>
                    Generated {extractionResult.tasks_created} actionable task(s). ({extractionResult.duplicates_skipped} duplicate(s) skipped).
                  </div>
                  {extractionResult.missing_information && (
                    <div style={{ fontSize: '0.75rem', color: 'var(--accent-gold)' }}>
                      ℹ Missing information noted: {extractionResult.missing_information}
                    </div>
                  )}
                </div>
              )}

              <div style={{ marginBottom: '0.5rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                {isImageDoc(selectedDoc.file_type) ? 'OCR Extracted Text (Stored locally):' : 'Extracted Plain Text (Stored locally):'}
              </div>
              <div className="modal-text-pre">
                {selectedDoc.extracted_text || (
                  <span style={{ color: 'var(--accent-gold)' }}>
                    (No readable text recognized in this document.)
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Edit Task Modal */}
      {editingTask && (
        <div className="modal-overlay" onClick={() => setEditingTask(null)}>
          <div className="modal-content" style={{ maxWidth: '520px' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title">Edit Actionable Task</div>
              <button className="btn-secondary" onClick={() => setEditingTask(null)}>✕</button>
            </div>
            <div className="modal-body">
              <div className="form-group">
                <label className="form-label">Task Title</label>
                <input
                  className="form-input"
                  value={editingTask.title}
                  onChange={(e) => setEditingTask({ ...editingTask, title: e.target.value })}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Deadline</label>
                <input
                  className="form-input"
                  value={editingTask.deadline || ''}
                  placeholder="e.g. November 10, 2026 or 2026-11-10"
                  onChange={(e) => setEditingTask({ ...editingTask, deadline: e.target.value })}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Deadline Type</label>
                <select
                  className="form-select"
                  value={editingTask.deadline_type}
                  onChange={(e) => setEditingTask({ ...editingTask, deadline_type: e.target.value })}
                >
                  <option value="explicit">Explicit Date</option>
                  <option value="ambiguous">Ambiguous / Inferred Date</option>
                  <option value="none">No Deadline</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Amount</label>
                <input
                  className="form-input"
                  value={editingTask.amount || ''}
                  placeholder="e.g. $75.00"
                  onChange={(e) => setEditingTask({ ...editingTask, amount: e.target.value })}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Priority</label>
                <select
                  className="form-select"
                  value={editingTask.priority}
                  onChange={(e) => setEditingTask({ ...editingTask, priority: e.target.value })}
                >
                  <option value="urgent">Urgent</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Status</label>
                <select
                  className="form-select"
                  value={editingTask.status}
                  onChange={(e) => setEditingTask({ ...editingTask, status: e.target.value })}
                >
                  <option value="pending">Pending Review</option>
                  <option value="confirmed">Confirmed</option>
                  <option value="completed">Completed</option>
                  <option value="dismissed">Dismissed</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Notes / Instructions</label>
                <input
                  className="form-input"
                  value={editingTask.notes || ''}
                  onChange={(e) => setEditingTask({ ...editingTask, notes: e.target.value })}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', marginTop: '1.25rem' }}>
                <button className="btn-secondary" onClick={() => setEditingTask(null)}>Cancel</button>
                <button className="btn-primary" onClick={handleSaveEditTask}>Save Changes</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Manual Task Modal */}
      {isManualTaskModalOpen && (
        <div className="modal-overlay" onClick={() => setIsManualTaskModalOpen(false)}>
          <div className="modal-content" style={{ maxWidth: '520px' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title">Create Manual Task</div>
              <button className="btn-secondary" onClick={() => setIsManualTaskModalOpen(false)}>✕</button>
            </div>
            <div className="modal-body">
              <div className="form-group">
                <label className="form-label">Task Title</label>
                <input
                  className="form-input"
                  placeholder="e.g. Schedule dentist appointment"
                  value={newTaskTitle}
                  onChange={(e) => setNewTaskTitle(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Deadline (Optional)</label>
                <input
                  className="form-input"
                  placeholder="e.g. 2026-11-15"
                  value={newTaskDeadline}
                  onChange={(e) => setNewTaskDeadline(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Amount (Optional)</label>
                <input
                  className="form-input"
                  placeholder="e.g. $50.00"
                  value={newTaskAmount}
                  onChange={(e) => setNewTaskAmount(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Priority</label>
                <select
                  className="form-select"
                  value={newTaskPriority}
                  onChange={(e) => setNewTaskPriority(e.target.value)}
                >
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                  <option value="low">Low</option>
                </select>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', marginTop: '1.25rem' }}>
                <button className="btn-secondary" onClick={() => setIsManualTaskModalOpen(false)}>Cancel</button>
                <button
                  className="btn-primary"
                  onClick={handleCreateManualTask}
                  disabled={!newTaskTitle.trim()}
                >
                  Create Task
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Reusable Viewport-Centered Confirmation Modal */}
      <ConfirmModal
        isOpen={confirmModal.isOpen}
        title={confirmModal.title}
        message={confirmModal.message}
        confirmLabel={confirmModal.confirmLabel}
        onConfirm={confirmModal.onConfirm}
        onCancel={closeConfirm}
      />

      {/* Footer */}
      <footer className="app-footer">
        SlothOS — Hacktoberfest Week 3 "Slow and Steady" Challenge · Local-First AI Life-Admin Assistant
      </footer>
    </div>
  );
}
