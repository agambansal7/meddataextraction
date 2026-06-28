import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { toast } from 'react-hot-toast'
import {
  getStudy,
  createVariable,
  deleteVariable,
  updateStudy,
  getStudyExtractionStatus,
} from '../services/api'
import { PlusIcon, TrashIcon, PencilIcon } from '@heroicons/react/24/outline'

interface Variable {
  id: string
  name: string
  display_name?: string
  description?: string
  variable_type: string
  required: boolean
  allowed_values?: string[]
  min_value?: number
  max_value?: number
  unit?: string
}

interface Study {
  id: string
  name: string
  description?: string
  status: string
  disease_area?: string
  study_type?: string
  variables: Variable[]
}

const VARIABLE_TYPES = [
  { value: 'text', label: 'Text' },
  { value: 'number', label: 'Number' },
  { value: 'integer', label: 'Integer' },
  { value: 'date', label: 'Date' },
  { value: 'boolean', label: 'Yes/No' },
  { value: 'categorical', label: 'Categorical' },
]

export default function StudyDetail() {
  const { id } = useParams<{ id: string }>()
  const [study, setStudy] = useState<Study | null>(null)
  const [loading, setLoading] = useState(true)
  const [showAddVariable, setShowAddVariable] = useState(false)
  const [extractionStatus, setExtractionStatus] = useState<any>(null)
  const [variableForm, setVariableForm] = useState({
    name: '',
    display_name: '',
    description: '',
    variable_type: 'text',
    required: false,
    extraction_prompt: '',
    allowed_values: '',
    min_value: '',
    max_value: '',
    unit: '',
  })

  useEffect(() => {
    if (id) {
      loadStudy()
      loadExtractionStatus()
    }
  }, [id])

  const loadStudy = async () => {
    try {
      const response = await getStudy(id!)
      setStudy(response.data)
    } catch (error) {
      toast.error('Failed to load study')
    } finally {
      setLoading(false)
    }
  }

  const loadExtractionStatus = async () => {
    try {
      const response = await getStudyExtractionStatus(id!)
      setExtractionStatus(response.data)
    } catch (error) {
      console.error('Failed to load extraction status')
    }
  }

  const handleAddVariable = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const data = {
        ...variableForm,
        allowed_values: variableForm.allowed_values
          ? variableForm.allowed_values.split(',').map((v) => v.trim())
          : null,
        min_value: variableForm.min_value ? parseFloat(variableForm.min_value) : null,
        max_value: variableForm.max_value ? parseFloat(variableForm.max_value) : null,
      }
      await createVariable(id!, data)
      toast.success('Variable added')
      setShowAddVariable(false)
      setVariableForm({
        name: '',
        display_name: '',
        description: '',
        variable_type: 'text',
        required: false,
        extraction_prompt: '',
        allowed_values: '',
        min_value: '',
        max_value: '',
        unit: '',
      })
      loadStudy()
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to add variable')
    }
  }

  const handleDeleteVariable = async (varId: string, name: string) => {
    if (!confirm(`Delete variable "${name}"?`)) return
    try {
      await deleteVariable(id!, varId)
      toast.success('Variable deleted')
      loadStudy()
    } catch (error) {
      toast.error('Failed to delete variable')
    }
  }

  const handleActivate = async () => {
    try {
      await updateStudy(id!, { status: 'active' })
      toast.success('Study activated')
      loadStudy()
    } catch (error) {
      toast.error('Failed to activate study')
    }
  }

  if (loading) {
    return <div className="text-center py-12 text-gray-500">Loading...</div>
  }

  if (!study) {
    return <div className="text-center py-12 text-red-500">Study not found</div>
  }

  return (
    <div>
      {/* Header */}
      <div className="flex justify-between items-start mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">{study.name}</h1>
          {study.description && (
            <p className="text-gray-600 mt-1">{study.description}</p>
          )}
          <div className="flex items-center space-x-4 mt-2 text-sm text-gray-500">
            {study.disease_area && <span>{study.disease_area}</span>}
            <span>{study.study_type}</span>
            <span
              className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                study.status === 'active'
                  ? 'bg-green-100 text-green-800'
                  : 'bg-gray-100 text-gray-800'
              }`}
            >
              {study.status}
            </span>
          </div>
        </div>
        <div className="flex space-x-3">
          {study.status === 'draft' && (
            <button onClick={handleActivate} className="btn-secondary">
              Activate Study
            </button>
          )}
          <Link to={`/studies/${id}/patients`} className="btn-primary">
            Manage Patients
          </Link>
        </div>
      </div>

      {/* Stats */}
      {extractionStatus && (
        <div className="grid grid-cols-4 gap-4 mb-8">
          <div className="card text-center">
            <p className="text-3xl font-bold text-gray-900">
              {extractionStatus.total_patients}
            </p>
            <p className="text-sm text-gray-500">Total Patients</p>
          </div>
          <div className="card text-center">
            <p className="text-3xl font-bold text-green-600">
              {extractionStatus.extractions_completed}
            </p>
            <p className="text-sm text-gray-500">Extracted</p>
          </div>
          <div className="card text-center">
            <p className="text-3xl font-bold text-blue-600">
              {extractionStatus.average_confidence
                ? `${(extractionStatus.average_confidence * 100).toFixed(0)}%`
                : '-'}
            </p>
            <p className="text-sm text-gray-500">Avg Confidence</p>
          </div>
          <div className="card text-center">
            <p className="text-3xl font-bold text-gray-900">
              {study.variables.length}
            </p>
            <p className="text-sm text-gray-500">Variables</p>
          </div>
        </div>
      )}

      {/* Quick Actions */}
      <div className="flex space-x-4 mb-8">
        <Link
          to={`/studies/${id}/patients`}
          className="btn-secondary flex-1 text-center"
        >
          Import Patients
        </Link>
        <Link
          to={`/studies/${id}/extractions`}
          className="btn-secondary flex-1 text-center"
        >
          Run Extraction
        </Link>
        <Link
          to={`/studies/${id}/review`}
          className="btn-secondary flex-1 text-center"
        >
          Review Results
        </Link>
      </div>

      {/* Variables */}
      <div className="card">
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-lg font-semibold">Variables</h2>
          <button
            onClick={() => setShowAddVariable(true)}
            className="btn-primary flex items-center text-sm"
          >
            <PlusIcon className="w-4 h-4 mr-1" />
            Add Variable
          </button>
        </div>

        {study.variables.length === 0 ? (
          <div className="text-center py-8 text-gray-500">
            <p>No variables defined yet.</p>
            <p className="text-sm">Add variables to define what data to extract.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-200">
                  <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                    Name
                  </th>
                  <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                    Type
                  </th>
                  <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                    Required
                  </th>
                  <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                    Description
                  </th>
                  <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {study.variables.map((variable) => (
                  <tr key={variable.id} className="border-b border-gray-100">
                    <td className="py-3 px-4">
                      <div className="font-medium text-gray-900">
                        {variable.display_name || variable.name}
                      </div>
                      <div className="text-xs text-gray-500">{variable.name}</div>
                    </td>
                    <td className="py-3 px-4 text-sm text-gray-600">
                      {variable.variable_type}
                    </td>
                    <td className="py-3 px-4">
                      {variable.required && (
                        <span className="text-xs bg-red-100 text-red-800 px-2 py-0.5 rounded">
                          Required
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-sm text-gray-600 max-w-xs truncate">
                      {variable.description}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() =>
                          handleDeleteVariable(variable.id, variable.name)
                        }
                        className="text-gray-400 hover:text-red-600"
                      >
                        <TrashIcon className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Variable Modal */}
      {showAddVariable && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <h2 className="text-xl font-semibold mb-4">Add Variable</h2>
            <form onSubmit={handleAddVariable} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Variable Name *
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    placeholder="e.g., patient_age"
                    value={variableForm.name}
                    onChange={(e) =>
                      setVariableForm({ ...variableForm, name: e.target.value })
                    }
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Display Name
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    placeholder="e.g., Patient Age"
                    value={variableForm.display_name}
                    onChange={(e) =>
                      setVariableForm({
                        ...variableForm,
                        display_name: e.target.value,
                      })
                    }
                  />
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Description
                </label>
                <textarea
                  className="input w-full"
                  rows={2}
                  placeholder="What should be extracted for this variable"
                  value={variableForm.description}
                  onChange={(e) =>
                    setVariableForm({
                      ...variableForm,
                      description: e.target.value,
                    })
                  }
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Type *
                  </label>
                  <select
                    className="input w-full"
                    value={variableForm.variable_type}
                    onChange={(e) =>
                      setVariableForm({
                        ...variableForm,
                        variable_type: e.target.value,
                      })
                    }
                  >
                    {VARIABLE_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-end">
                  <label className="flex items-center">
                    <input
                      type="checkbox"
                      className="mr-2"
                      checked={variableForm.required}
                      onChange={(e) =>
                        setVariableForm({
                          ...variableForm,
                          required: e.target.checked,
                        })
                      }
                    />
                    <span className="text-sm text-gray-700">Required</span>
                  </label>
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Extraction Hint
                </label>
                <textarea
                  className="input w-full"
                  rows={2}
                  placeholder="Specific instructions for extracting this variable"
                  value={variableForm.extraction_prompt}
                  onChange={(e) =>
                    setVariableForm({
                      ...variableForm,
                      extraction_prompt: e.target.value,
                    })
                  }
                />
              </div>

              {variableForm.variable_type === 'categorical' && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Allowed Values (comma-separated)
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    placeholder="e.g., Male, Female, Other"
                    value={variableForm.allowed_values}
                    onChange={(e) =>
                      setVariableForm({
                        ...variableForm,
                        allowed_values: e.target.value,
                      })
                    }
                  />
                </div>
              )}

              {['number', 'integer'].includes(variableForm.variable_type) && (
                <div className="grid grid-cols-3 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Min Value
                    </label>
                    <input
                      type="number"
                      className="input w-full"
                      value={variableForm.min_value}
                      onChange={(e) =>
                        setVariableForm({
                          ...variableForm,
                          min_value: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Max Value
                    </label>
                    <input
                      type="number"
                      className="input w-full"
                      value={variableForm.max_value}
                      onChange={(e) =>
                        setVariableForm({
                          ...variableForm,
                          max_value: e.target.value,
                        })
                      }
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">
                      Unit
                    </label>
                    <input
                      type="text"
                      className="input w-full"
                      placeholder="e.g., kg, mmHg"
                      value={variableForm.unit}
                      onChange={(e) =>
                        setVariableForm({ ...variableForm, unit: e.target.value })
                      }
                    />
                  </div>
                </div>
              )}

              <div className="flex justify-end space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => setShowAddVariable(false)}
                  className="btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary">
                  Add Variable
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
