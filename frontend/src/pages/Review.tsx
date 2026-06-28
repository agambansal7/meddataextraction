import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { toast } from 'react-hot-toast'
import { getStudy, getValuesNeedingReview, reviewValue } from '../services/api'
import {
  CheckIcon,
  XMarkIcon,
  PencilIcon,
} from '@heroicons/react/24/outline'

interface ReviewItem {
  id: string
  patient_id: string
  patient_study_id?: string
  variable_name: string
  variable_display_name?: string
  value: string
  confidence: number
  evidence_text?: string
  validation_errors?: string[]
}

export default function Review() {
  const { id: studyId } = useParams<{ id: string }>()
  const [study, setStudy] = useState<any>(null)
  const [items, setItems] = useState<ReviewItem[]>([])
  const [loading, setLoading] = useState(true)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editValue, setEditValue] = useState('')
  const [reviewNotes, setReviewNotes] = useState('')

  useEffect(() => {
    loadData()
  }, [studyId])

  const loadData = async () => {
    try {
      const [studyRes, reviewRes] = await Promise.all([
        getStudy(studyId!),
        getValuesNeedingReview(studyId!),
      ])
      setStudy(studyRes.data)
      setItems(reviewRes.data)
    } catch (error) {
      toast.error('Failed to load review items')
    } finally {
      setLoading(false)
    }
  }

  const handleApprove = async (id: string) => {
    try {
      await reviewValue(id, { decision: 'approved' })
      toast.success('Approved')
      setItems((prev) => prev.filter((item) => item.id !== id))
    } catch (error) {
      toast.error('Failed to approve')
    }
  }

  const handleReject = async (id: string) => {
    try {
      await reviewValue(id, { decision: 'rejected' })
      toast.success('Rejected')
      setItems((prev) => prev.filter((item) => item.id !== id))
    } catch (error) {
      toast.error('Failed to reject')
    }
  }

  const handleCorrect = async (id: string) => {
    if (!editValue) {
      toast.error('Please enter a corrected value')
      return
    }
    try {
      await reviewValue(id, {
        decision: 'corrected',
        corrected_value: editValue,
        review_notes: reviewNotes,
      })
      toast.success('Corrected')
      setItems((prev) => prev.filter((item) => item.id !== id))
      setEditingId(null)
      setEditValue('')
      setReviewNotes('')
    } catch (error) {
      toast.error('Failed to correct')
    }
  }

  if (loading) {
    return <div className="text-center py-12 text-gray-500">Loading...</div>
  }

  return (
    <div>
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Review</h1>
          <p className="text-gray-600">{study?.name}</p>
        </div>
        <div className="text-sm text-gray-500">
          {items.length} items need review
        </div>
      </div>

      {items.length === 0 ? (
        <div className="card text-center py-12">
          <CheckIcon className="w-12 h-12 text-green-500 mx-auto mb-4" />
          <p className="text-lg font-medium text-gray-900">All caught up!</p>
          <p className="text-gray-500">No items need review right now.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <div key={item.id} className="card">
              <div className="flex justify-between items-start mb-4">
                <div>
                  <span className="text-sm text-gray-500">
                    Patient: {item.patient_study_id || item.patient_id.slice(0, 8)}
                  </span>
                  <h3 className="text-lg font-medium">
                    {item.variable_display_name || item.variable_name}
                  </h3>
                </div>
                <span
                  className={`px-2 py-1 rounded-full text-xs font-medium ${
                    item.confidence >= 0.8
                      ? 'bg-green-100 text-green-800'
                      : item.confidence >= 0.6
                      ? 'bg-yellow-100 text-yellow-800'
                      : 'bg-red-100 text-red-800'
                  }`}
                >
                  {(item.confidence * 100).toFixed(0)}% confidence
                </span>
              </div>

              <div className="grid grid-cols-2 gap-6 mb-4">
                <div>
                  <label className="block text-sm font-medium text-gray-500 mb-1">
                    Extracted Value
                  </label>
                  <div className="p-3 bg-gray-50 rounded-lg text-gray-900">
                    {item.value || <span className="text-gray-400">Empty</span>}
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-500 mb-1">
                    Evidence
                  </label>
                  <div className="p-3 bg-blue-50 rounded-lg text-gray-700 text-sm max-h-32 overflow-y-auto">
                    {item.evidence_text || (
                      <span className="text-gray-400">No evidence captured</span>
                    )}
                  </div>
                </div>
              </div>

              {item.validation_errors && item.validation_errors.length > 0 && (
                <div className="mb-4 p-3 bg-red-50 rounded-lg">
                  <p className="text-sm font-medium text-red-800 mb-1">
                    Validation Issues:
                  </p>
                  <ul className="text-sm text-red-700 list-disc list-inside">
                    {item.validation_errors.map((err, i) => (
                      <li key={i}>{err}</li>
                    ))}
                  </ul>
                </div>
              )}

              {editingId === item.id ? (
                <div className="space-y-3 pt-4 border-t border-gray-200">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Corrected Value
                    </label>
                    <input
                      type="text"
                      className="input w-full"
                      value={editValue}
                      onChange={(e) => setEditValue(e.target.value)}
                      placeholder="Enter correct value"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Notes (optional)
                    </label>
                    <textarea
                      className="input w-full"
                      rows={2}
                      value={reviewNotes}
                      onChange={(e) => setReviewNotes(e.target.value)}
                      placeholder="Reason for correction"
                    />
                  </div>
                  <div className="flex space-x-3">
                    <button
                      onClick={() => handleCorrect(item.id)}
                      className="btn-primary"
                    >
                      Save Correction
                    </button>
                    <button
                      onClick={() => {
                        setEditingId(null)
                        setEditValue('')
                        setReviewNotes('')
                      }}
                      className="btn-secondary"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex justify-end space-x-3 pt-4 border-t border-gray-200">
                  <button
                    onClick={() => handleReject(item.id)}
                    className="flex items-center px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                  >
                    <XMarkIcon className="w-5 h-5 mr-1" />
                    Reject
                  </button>
                  <button
                    onClick={() => {
                      setEditingId(item.id)
                      setEditValue(item.value || '')
                    }}
                    className="flex items-center px-4 py-2 text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                  >
                    <PencilIcon className="w-5 h-5 mr-1" />
                    Correct
                  </button>
                  <button
                    onClick={() => handleApprove(item.id)}
                    className="flex items-center px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors"
                  >
                    <CheckIcon className="w-5 h-5 mr-1" />
                    Approve
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
