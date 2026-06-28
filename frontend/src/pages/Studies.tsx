import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from 'react-hot-toast'
import { getStudies, createStudy, deleteStudy } from '../services/api'
import { PlusIcon, TrashIcon } from '@heroicons/react/24/outline'

interface Study {
  id: string
  name: string
  description?: string
  status: string
  disease_area?: string
  study_type?: string
  protocol_number?: string
  irb_number?: string
  created_at: string
  variables: any[]
}

export default function Studies() {
  const navigate = useNavigate()
  const [studies, setStudies] = useState<Study[]>([])
  const [loading, setLoading] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    disease_area: '',
    study_type: 'retrospective',
    protocol_number: '',
    irb_number: '',
  })

  useEffect(() => {
    loadStudies()
  }, [])

  const loadStudies = async () => {
    try {
      const response = await getStudies()
      setStudies(response.data)
    } catch (error) {
      console.error('Failed to load studies:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const response = await createStudy(formData)
      toast.success('Study created successfully')
      navigate(`/studies/${response.data.id}`)
    } catch (error: any) {
      toast.error(error.response?.data?.detail || 'Failed to create study')
    }
  }

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Are you sure you want to delete "${name}"?`)) return

    try {
      await deleteStudy(id)
      toast.success('Study deleted')
      loadStudies()
    } catch (error) {
      toast.error('Failed to delete study')
    }
  }

  return (
    <div>
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Studies</h1>
          <p className="text-gray-600">Manage your research studies</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="btn-primary flex items-center"
        >
          <PlusIcon className="w-5 h-5 mr-2" />
          New Study
        </button>
      </div>

      {/* Create Modal */}
      {showCreate && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-lg">
            <h2 className="text-xl font-semibold mb-4">Create New Study</h2>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Study Name *
                </label>
                <input
                  type="text"
                  className="input w-full"
                  value={formData.name}
                  onChange={(e) =>
                    setFormData({ ...formData, name: e.target.value })
                  }
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Description
                </label>
                <textarea
                  className="input w-full"
                  rows={3}
                  value={formData.description}
                  onChange={(e) =>
                    setFormData({ ...formData, description: e.target.value })
                  }
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Disease Area
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    placeholder="e.g., Cardiology"
                    value={formData.disease_area}
                    onChange={(e) =>
                      setFormData({ ...formData, disease_area: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Study Type
                  </label>
                  <select
                    className="input w-full"
                    value={formData.study_type}
                    onChange={(e) =>
                      setFormData({ ...formData, study_type: e.target.value })
                    }
                  >
                    <option value="retrospective">Retrospective</option>
                    <option value="prospective">Prospective</option>
                    <option value="registry">Registry</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    Protocol Number
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    value={formData.protocol_number}
                    onChange={(e) =>
                      setFormData({ ...formData, protocol_number: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    IRB Number
                  </label>
                  <input
                    type="text"
                    className="input w-full"
                    value={formData.irb_number}
                    onChange={(e) =>
                      setFormData({ ...formData, irb_number: e.target.value })
                    }
                  />
                </div>
              </div>
              <div className="flex justify-end space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary">
                  Create Study
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Studies List */}
      {loading ? (
        <div className="text-center py-12 text-gray-500">Loading...</div>
      ) : studies.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-gray-500 mb-4">No studies yet</p>
          <button onClick={() => setShowCreate(true)} className="btn-primary">
            Create your first study
          </button>
        </div>
      ) : (
        <div className="grid gap-4">
          {studies.map((study) => (
            <div key={study.id} className="card">
              <div className="flex justify-between items-start">
                <Link to={`/studies/${study.id}`} className="flex-1">
                  <h3 className="text-lg font-semibold text-gray-900 hover:text-blue-600">
                    {study.name}
                  </h3>
                  {study.description && (
                    <p className="text-gray-600 text-sm mt-1">{study.description}</p>
                  )}
                  <div className="flex items-center space-x-4 mt-3 text-sm text-gray-500">
                    {study.disease_area && <span>{study.disease_area}</span>}
                    <span>{study.study_type || 'Retrospective'}</span>
                    <span>{study.variables?.length || 0} variables</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        study.status === 'active'
                          ? 'bg-green-100 text-green-800'
                          : study.status === 'completed'
                          ? 'bg-blue-100 text-blue-800'
                          : 'bg-gray-100 text-gray-800'
                      }`}
                    >
                      {study.status}
                    </span>
                  </div>
                </Link>
                <button
                  onClick={() => handleDelete(study.id, study.name)}
                  className="p-2 text-gray-400 hover:text-red-600"
                >
                  <TrashIcon className="w-5 h-5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
