import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { toast } from 'react-hot-toast'
import {
  getStudy,
  getPatients,
  startExtraction,
  getStudyExtractionStatus,
  exportToExcel,
  exportToCsv,
} from '../services/api'
import {
  PlayIcon,
  ArrowDownTrayIcon,
  CheckCircleIcon,
  ExclamationCircleIcon,
} from '@heroicons/react/24/outline'

export default function Extractions() {
  const { id: studyId } = useParams<{ id: string }>()
  const [study, setStudy] = useState<any>(null)
  const [patients, setPatients] = useState<any[]>([])
  const [status, setStatus] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [extracting, setExtracting] = useState(false)
  const [selectedPatients, setSelectedPatients] = useState<string[]>([])

  useEffect(() => {
    loadData()
  }, [studyId])

  const loadData = async () => {
    try {
      const [studyRes, patientsRes, statusRes] = await Promise.all([
        getStudy(studyId!),
        getPatients(studyId!),
        getStudyExtractionStatus(studyId!),
      ])
      setStudy(studyRes.data)
      setPatients(patientsRes.data)
      setStatus(statusRes.data)
    } catch (error) {
      toast.error('Failed to load data')
    } finally {
      setLoading(false)
    }
  }

  const handleExtract = async () => {
    const patientIds =
      selectedPatients.length > 0
        ? selectedPatients
        : patients.map((p) => p.id)

    if (patientIds.length === 0) {
      toast.error('No patients to extract')
      return
    }

    setExtracting(true)
    try {
      await startExtraction({ patient_ids: patientIds })
      toast.success(`Extraction started for ${patientIds.length} patients`)
      // Poll for status
      setTimeout(loadData, 5000)
    } catch (error) {
      toast.error('Failed to start extraction')
    } finally {
      setExtracting(false)
    }
  }

  const handleExportExcel = async () => {
    try {
      const response = await exportToExcel({
        study_id: studyId,
        include_evidence: true,
      })
      const blob = new Blob([response.data], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      })
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${study?.name || 'export'}.xlsx`
      a.click()
      toast.success('Excel exported')
    } catch (error) {
      toast.error('Failed to export')
    }
  }

  const handleExportCsv = async () => {
    try {
      const response = await exportToCsv(studyId!)
      const blob = new Blob([response.data], { type: 'text/csv' })
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${study?.name || 'export'}.csv`
      a.click()
      toast.success('CSV exported')
    } catch (error) {
      toast.error('Failed to export')
    }
  }

  const togglePatient = (id: string) => {
    setSelectedPatients((prev) =>
      prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]
    )
  }

  const selectAll = () => {
    if (selectedPatients.length === patients.length) {
      setSelectedPatients([])
    } else {
      setSelectedPatients(patients.map((p) => p.id))
    }
  }

  if (loading) {
    return <div className="text-center py-12 text-gray-500">Loading...</div>
  }

  const pendingPatients = patients.filter((p) => p.status === 'pending')
  const extractedPatients = patients.filter(
    (p) => p.status === 'extracted' || p.status === 'review_needed'
  )

  return (
    <div>
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Extractions</h1>
          <p className="text-gray-600">{study?.name}</p>
        </div>
        <div className="flex space-x-3">
          <button onClick={handleExportCsv} className="btn-secondary flex items-center">
            <ArrowDownTrayIcon className="w-5 h-5 mr-2" />
            Export CSV
          </button>
          <button onClick={handleExportExcel} className="btn-secondary flex items-center">
            <ArrowDownTrayIcon className="w-5 h-5 mr-2" />
            Export Excel
          </button>
          <button
            onClick={handleExtract}
            disabled={extracting || patients.length === 0}
            className="btn-primary flex items-center"
          >
            <PlayIcon className="w-5 h-5 mr-2" />
            {extracting ? 'Extracting...' : 'Run Extraction'}
          </button>
        </div>
      </div>

      {/* Status Cards */}
      <div className="grid grid-cols-4 gap-4 mb-8">
        <div className="card text-center">
          <p className="text-3xl font-bold text-gray-900">
            {status?.total_patients || 0}
          </p>
          <p className="text-sm text-gray-500">Total Patients</p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-green-600">
            {status?.extractions_completed || 0}
          </p>
          <p className="text-sm text-gray-500">Extracted</p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-yellow-600">
            {status?.patient_status?.review_needed || 0}
          </p>
          <p className="text-sm text-gray-500">Needs Review</p>
        </div>
        <div className="card text-center">
          <p className="text-3xl font-bold text-blue-600">
            {status?.average_confidence
              ? `${(status.average_confidence * 100).toFixed(0)}%`
              : '-'}
          </p>
          <p className="text-sm text-gray-500">Avg Confidence</p>
        </div>
      </div>

      {/* Variables Info */}
      <div className="card mb-6">
        <h2 className="text-lg font-semibold mb-3">Variables to Extract</h2>
        <div className="flex flex-wrap gap-2">
          {study?.variables?.map((v: any) => (
            <span
              key={v.id}
              className="px-3 py-1 bg-gray-100 text-gray-700 rounded-full text-sm"
            >
              {v.display_name || v.name}
              {v.required && <span className="text-red-500 ml-1">*</span>}
            </span>
          ))}
        </div>
        {(!study?.variables || study.variables.length === 0) && (
          <p className="text-gray-500 text-sm">
            No variables defined.{' '}
            <Link to={`/studies/${studyId}`} className="text-blue-600">
              Add variables
            </Link>{' '}
            before extracting.
          </p>
        )}
      </div>

      {/* Patients Table */}
      <div className="card">
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-lg font-semibold">Patients</h2>
          <button onClick={selectAll} className="text-sm text-blue-600">
            {selectedPatients.length === patients.length
              ? 'Deselect All'
              : 'Select All'}
          </button>
        </div>

        {patients.length === 0 ? (
          <div className="text-center py-8 text-gray-500">
            <p>No patients. Add patients first.</p>
            <Link to={`/studies/${studyId}/patients`} className="text-blue-600">
              Add Patients
            </Link>
          </div>
        ) : (
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-3 px-4 w-10">
                  <input
                    type="checkbox"
                    checked={selectedPatients.length === patients.length}
                    onChange={selectAll}
                  />
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Patient
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Documents
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Status
                </th>
                <th className="text-left py-3 px-4 text-sm font-medium text-gray-500">
                  Confidence
                </th>
              </tr>
            </thead>
            <tbody>
              {patients.map((patient) => (
                <tr key={patient.id} className="border-b border-gray-100">
                  <td className="py-3 px-4">
                    <input
                      type="checkbox"
                      checked={selectedPatients.includes(patient.id)}
                      onChange={() => togglePatient(patient.id)}
                    />
                  </td>
                  <td className="py-3 px-4 font-medium">
                    {patient.study_id_number || patient.id.slice(0, 8)}
                  </td>
                  <td className="py-3 px-4 text-gray-600">
                    {patient.document_count} documents
                  </td>
                  <td className="py-3 px-4">
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${
                        patient.status === 'extracted'
                          ? 'bg-green-100 text-green-800'
                          : patient.status === 'review_needed'
                          ? 'bg-yellow-100 text-yellow-800'
                          : patient.status === 'in_progress'
                          ? 'bg-blue-100 text-blue-800'
                          : 'bg-gray-100 text-gray-800'
                      }`}
                    >
                      {patient.status === 'extracted' && (
                        <CheckCircleIcon className="w-3 h-3 mr-1" />
                      )}
                      {patient.status === 'review_needed' && (
                        <ExclamationCircleIcon className="w-3 h-3 mr-1" />
                      )}
                      {patient.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-gray-600">
                    {patient.status === 'extracted' ||
                    patient.status === 'review_needed'
                      ? '-'
                      : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
