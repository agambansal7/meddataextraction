import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api = axios.create({
  baseURL: `${API_URL}/api`,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Add auth token to requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Handle auth errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

// Auth
export const login = (email: string, password: string) =>
  api.post('/auth/login', new URLSearchParams({ username: email, password }), {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })

export const register = (data: { email: string; password: string; full_name: string }) =>
  api.post('/auth/register', data)

export const getCurrentUser = () => api.get('/auth/me')

// Studies
export const getStudies = () => api.get('/studies')
export const getStudy = (id: string) => api.get(`/studies/${id}`)
export const createStudy = (data: any) => api.post('/studies', data)
export const updateStudy = (id: string, data: any) => api.patch(`/studies/${id}`, data)
export const deleteStudy = (id: string) => api.delete(`/studies/${id}`)

// Variables
export const getVariables = (studyId: string) => api.get(`/studies/${studyId}/variables`)
export const createVariable = (studyId: string, data: any) =>
  api.post(`/studies/${studyId}/variables`, data)
export const createVariablesBulk = (studyId: string, variables: any[]) =>
  api.post(`/studies/${studyId}/variables/bulk`, variables)
export const updateVariable = (studyId: string, variableId: string, data: any) =>
  api.patch(`/studies/${studyId}/variables/${variableId}`, data)
export const deleteVariable = (studyId: string, variableId: string) =>
  api.delete(`/studies/${studyId}/variables/${variableId}`)

// Patients
export const getPatients = (studyId: string) => api.get(`/patients?study_id=${studyId}`)
export const createPatient = (data: any) => api.post('/patients', data)
export const createPatientsBulk = (studyId: string, patients: any[]) =>
  api.post(`/patients/bulk?study_id=${studyId}`, patients)
export const deletePatient = (id: string) => api.delete(`/patients/${id}`)

// Documents
export const getDocuments = (patientId: string) => api.get(`/patients/${patientId}/documents`)
export const uploadDocument = (patientId: string, formData: FormData) =>
  api.post(`/patients/${patientId}/documents/upload`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
export const addTextDocument = (patientId: string, data: any) =>
  api.post(`/patients/${patientId}/documents/text`, null, { params: data })

// Extractions
export const startExtraction = (data: { patient_ids: string[]; variable_ids?: string[] }) =>
  api.post('/extractions/start', data)
export const extractSinglePatient = (patientId: string) =>
  api.post(`/extractions/extract-single/${patientId}`)
export const getExtraction = (id: string) => api.get(`/extractions/${id}`)
export const getPatientExtractions = (patientId: string) =>
  api.get(`/extractions/patient/${patientId}`)
export const getStudyExtractionStatus = (studyId: string) =>
  api.get(`/extractions/study/${studyId}/status`)
export const getValuesNeedingReview = (studyId: string) =>
  api.get(`/extractions/study/${studyId}/needs-review`)
export const reviewValue = (valueId: string, data: any) =>
  api.post(`/extractions/values/${valueId}/review`, data)

// Exports
export const exportToExcel = (data: any) =>
  api.post('/exports/excel', data, { responseType: 'blob' })
export const exportToCsv = (studyId: string) =>
  api.get(`/exports/csv/${studyId}`, { responseType: 'blob' })
export const exportToRedcap = (data: any, redcapConfig: any) =>
  api.post('/exports/redcap', data, { params: redcapConfig })

// FHIR
export const testFhirConnection = (config: any) => api.post('/fhir/test-connection', config)
export const searchFhirPatients = (data: any) => api.post('/fhir/search-patients', data)
export const importFhirPatient = (studyId: string, fhirPatientId: string) =>
  api.post('/fhir/import-patient', null, {
    params: { study_id: studyId, fhir_patient_id: fhirPatientId },
  })
export const getSandboxPatients = (count: number = 10) =>
  api.get(`/fhir/sandbox/sample-patients?count=${count}`)

export default api
