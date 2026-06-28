import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getStudies } from '../services/api'
import {
  DocumentTextIcon,
  UsersIcon,
  ChartBarIcon,
  PlusIcon,
} from '@heroicons/react/24/outline'

interface Study {
  id: string
  name: string
  status: string
  disease_area?: string
  created_at: string
  variables: any[]
}

export default function Dashboard() {
  const [studies, setStudies] = useState<Study[]>([])
  const [loading, setLoading] = useState(true)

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

  const stats = [
    {
      name: 'Total Studies',
      value: studies.length,
      icon: DocumentTextIcon,
      color: 'bg-blue-500',
    },
    {
      name: 'Active Studies',
      value: studies.filter((s) => s.status === 'active').length,
      icon: ChartBarIcon,
      color: 'bg-green-500',
    },
    {
      name: 'Total Variables',
      value: studies.reduce((sum, s) => sum + (s.variables?.length || 0), 0),
      icon: UsersIcon,
      color: 'bg-purple-500',
    },
  ]

  return (
    <div>
      <div className="flex justify-between items-center mb-8">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-600">
            Welcome to MedDataExtraction - your clinical research data platform
          </p>
        </div>
        <Link to="/studies" className="btn-primary flex items-center">
          <PlusIcon className="w-5 h-5 mr-2" />
          New Study
        </Link>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        {stats.map((stat) => (
          <div key={stat.name} className="card flex items-center">
            <div className={`${stat.color} p-3 rounded-lg`}>
              <stat.icon className="w-6 h-6 text-white" />
            </div>
            <div className="ml-4">
              <p className="text-sm text-gray-500">{stat.name}</p>
              <p className="text-2xl font-bold text-gray-900">{stat.value}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Recent Studies */}
      <div className="card">
        <h2 className="text-lg font-semibold text-gray-900 mb-4">
          Recent Studies
        </h2>
        {loading ? (
          <div className="text-center py-8 text-gray-500">Loading...</div>
        ) : studies.length === 0 ? (
          <div className="text-center py-8">
            <DocumentTextIcon className="w-12 h-12 text-gray-400 mx-auto mb-4" />
            <p className="text-gray-500 mb-4">No studies yet</p>
            <Link to="/studies" className="btn-primary">
              Create your first study
            </Link>
          </div>
        ) : (
          <div className="space-y-4">
            {studies.slice(0, 5).map((study) => (
              <Link
                key={study.id}
                to={`/studies/${study.id}`}
                className="block p-4 border border-gray-200 rounded-lg hover:border-blue-300 hover:bg-blue-50 transition-colors"
              >
                <div className="flex justify-between items-start">
                  <div>
                    <h3 className="font-medium text-gray-900">{study.name}</h3>
                    <p className="text-sm text-gray-500">
                      {study.disease_area || 'No disease area'} •{' '}
                      {study.variables?.length || 0} variables
                    </p>
                  </div>
                  <span
                    className={`px-2 py-1 text-xs font-medium rounded-full ${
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
            ))}
          </div>
        )}
      </div>

      {/* Quick Actions */}
      <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="card">
          <h3 className="font-semibold text-gray-900 mb-2">Quick Start Guide</h3>
          <ol className="list-decimal list-inside text-sm text-gray-600 space-y-2">
            <li>Create a study with your research variables</li>
            <li>Import patients from FHIR or upload documents</li>
            <li>Run AI-powered extraction</li>
            <li>Review and validate results</li>
            <li>Export to REDCap or Excel</li>
          </ol>
        </div>
        <div className="card">
          <h3 className="font-semibold text-gray-900 mb-2">FHIR Integration</h3>
          <p className="text-sm text-gray-600 mb-4">
            Connect to Epic or other FHIR-enabled EMR systems to import patient data directly.
          </p>
          <Link to="/studies" className="text-blue-600 text-sm font-medium hover:underline">
            Configure FHIR Connection →
          </Link>
        </div>
      </div>
    </div>
  )
}
