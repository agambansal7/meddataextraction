import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { toast } from 'react-hot-toast'
import {
  getStudy,
  getPatients,
  createPatient,
  deletePatient,
  uploadDocument,
  getSandboxPatients,
  importFhirPatient,
} from '../services/api'
import {
  PlusIcon,
  TrashIcon,
  DocumentArrowUpIcon,
  CloudArrowDownIcon,
} from '@heroicons/react/24/outline'

interface Patient {
  id: string
  mrn?: string
  study_id_number?: string
  fhir_patient_id?: string
  status: string
  document_count: number
}

export default function Patients() {
  const { id: studyId } = useParams<{ id: string }>()
  const [study, setStudy] = useState<any>(null)
  const [patients, setPatients] = useState<Patient[]>([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [showFhir, setShowFhir] = useState(false)
  const [sandboxPatients, setSandboxPatients] = useState<any[]>([])
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploadingFor, setUploadingFor] = useState<string | null>(null)
  const [formData, setFormData] = useState({
    mrn: '',
    study_id_number: '',
  })

  useEffect(() => {
    loadData()
  }, [studyId])

  const loadData = async () => {
    try {
      const [studyRes, patientsRes] = await Promise.all([
        getStudy(studyId!),
        getPatients(studyId!),
      ])
      setStudy(studyRes.data)
      setPatients(patientsRes.data)
    } catch (error) {
      toast.error('Failed to load data')
    } finally {
      setLoading(false)
    }
  }

  const handleAddPatient = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await createPatient({
        study_id: studyId,
        ...formData,
      })
      toast.success('Patient added')
      setShowAdd(false)
      setFormData({ mrn: '', study_id_number: '' })
      loadData()
    } catch (error) {
      toast.error('Failed to add patient')
    }
  }

  const handleDelete = async (patientId: string) => {
    if (!confirm('Delete this patient and all their documents?')) return
    try {
      await deletePatient(patientId)
      toast.success('Patient deleted')
      loadData()
    } catch (error) {
      toast.error('Failed to delete patient')
    }
  }

  const handleFileUpload = async (patientId: string) => {
    if (!selectedFile) return

    try {
      const formData = new FormData()
      formData.append('file', selectedFile)
      formData.append('document_type', 'clinical_note')

      await uploadDocument(patientId, formData)
      toast.success('Document uploaded')
      setSelectedFile(null)
      setUploadingFor(null)
      loadData()
    } catch (error) {
      toast.error('Failed to upload document')
    }
  }

  const loadSandboxPatients = async () => {
    try {
      const response = await getSandboxPatients(10)
      setSandboxPatients(response.data.patients)
      setShowFhir(true)
    } catch (error) {
      toast.error('Failed to load sandbox patients')
    }
  }

  const handleImportFhir = async (fhirId: string) => {
    try {
      await importFhirPatient(studyId!, fhirId)
      toast.success('Patient imported from FHIR')
      setShowFhir(false)
      loadData()
    } catch (error) {
      toast.error('Failed to import patient')
    }
  }

  if (loading) {
    return <div className="text-center py-12 text-gray-500">Loading...</div>
  }

  return (
    <div>
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Patients</h1>
          <p className="text-gray-600">{study?.name}</p>
        </div>
        <div className="flex space-x-3">
          <button onClick={loadSandboxPatients} className="btn-secondary flex items-center">
            <CloudArrowDownIcon className="w-5 h-5 mr-2" />
            Import from FHIR
          </button>
          <button
            onClick={() => setShowAdd(true)}
            className="btn-primary flex items-center"
          >
            <PlusIcon className="w-5 h-5 mr-2" />
            Add Patient
          </button>
        </div>
      </div>

      {/* Add Patient Modal */}
      {showAdd && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-md">
            <h2 className="text-xl font-semibold mb-4">Add Patient</h2>
            <form onSubmit={handleAddPatient} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  MRN
                </label>
                <input
                  type="text"
                  className="input w-full"
                  value={formData.mrn}
                  onChange={(e) =>
                    setFormData({ ...formData, mrn: e.target.value })
                  }
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Study ID
                </label>
                <input
                  type="text"
                  className="input w-full"
                  value={formData.study_id_number}
                  onChange={(e) =>
                    setFormData({ ...formData, study_id_number: e.target.value })
                  }
                />
              </div>
              <div className="flex justify-end space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => setShowAdd(false)}
                  className="btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary">
                  Add Patient
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* FHIR Import Modal */}
      {showFhir && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-2xl max-h-[80vh] overflow-y-auto">
            <h2 className="text-xl font-semibold mb-4">
              Import from Epic Sandbox
            </h2>
            <p className="text-sm text-gray-600 mb-4">
              Select patients to import from the Epic FHIR sandbox
            </p>
            <div className="space-y-2">
              {sandboxPatients.map((patient) => (
                <div
                  key={patient.id}
                  className="flex justify-between items-center p-3 border border-gray-200 rounded-lg hover:bg-gray-50"
                >
                  <div>
                    <p className="font-medium">{patient.name}</p>
                    <p className="text-sm text-gray-500">
                      {patient.gender} • DOB: {patient.birthDate}
                    </p>
                  </div>
                  <button
                    onClick={() => handleImportFhir(patient.id)}
                    className="btn-primary text-sm"
                  >
                    Import
                  </button>
                </div>
              ))}
            </div>
            <div className="flex justify-end mt-4">
              <button
                onClick={() => setShowFhir(false)}
                className="btn-secondary"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Patients List */}
      {patients.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-gray-500 mb-4">No patients yet</p>
          <div className="flex justify-center space-x-3">
            <button onClick={() => setShowAdd(true)} className="btn-primary">
              Add Patient Manually
            </button>
            <button onClick={loadSandboxPatients} className="btn-secondary">
              Import from FHIR
            </button>
          </div>
        </div>
      ) : (
        <div className="card">
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Patient ID
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  MRN
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Status
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Documents
                </th>
                <th className="text-right py-3 px-4 text-sm font-medium text-gray-500">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {patients.map((patient) => (
                <tr key={patient.id} className="border-b border-gray-100">
                  <td className="py-3 px-4 font-medium">
                    {patient.study_id_number || patient.id.slice(0, 8)}
                  </td>
                  <td className="py-3 px-4 text-gray-600">
                    {patient.mrn || '-'}
                  </td>
                  <td className="py-3 px-4">
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        patient.status === 'extracted'
                          ? 'bg-green-100 text-green-800'
                          : patient.status === 'review_needed'
                          ? 'bg-yellow-100 text-yellow-800'
                          : 'bg-gray-100 text-gray-800'
                      }`}
                    >
                      {patient.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-gray-600">
                    {patient.document_count} documents
                  </td>
                  <td className="py-3 px-4 text-right">
                    <div className="flex justify-end space-x-2">
                      {uploadingFor === patient.id ? (
                        <div className="flex items-center space-x-2">
                          <input
                            type="file"
                            accept=".pdf,.txt"
                            onChange={(e) =>
                              setSelectedFile(e.target.files?.[0] || null)
                            }
                            className="text-sm"
                          />
                          <button
                            onClick={() => handleFileUpload(patient.id)}
                            disabled={!selectedFile}
                            className="btn-primary text-sm"
                          >
                            Upload
                          </button>
                          <button
                            onClick={() => setUploadingFor(null)}
                            className="text-gray-400"
                          >
                            ×
                          </button>
                        </div>
                      ) : (
                        <>
                          <button
                            onClick={() => setUploadingFor(patient.id)}
                            className="p-1 text-gray-400 hover:text-blue-600"
                            title="Upload document"
                          >
                            <DocumentArrowUpIcon className="w-5 h-5" />
                          </button>
                          <button
                            onClick={() => handleDelete(patient.id)}
                            className="p-1 text-gray-400 hover:text-red-600"
                            title="Delete"
                          >
                            <TrashIcon className="w-5 h-5" />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
