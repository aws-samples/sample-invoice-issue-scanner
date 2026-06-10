// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import { useState, useCallback } from 'react'

const SESSION_KEY = 'iris_authenticated'

export function useAuth() {
  const [authenticated, setAuthenticated] = useState(
    () => sessionStorage.getItem(SESSION_KEY) === 'true'
  )

  // PROTOTYPE ONLY — replace with Amazon Cognito for production
  const DEMO_USER = import.meta.env.VITE_DEMO_USERNAME || 'admin'
  const DEMO_PASS = import.meta.env.VITE_DEMO_PASSWORD || 'change-me'

  const login = useCallback((username: string, password: string): boolean => {
    if (username === DEMO_USER && password === DEMO_PASS) {
      sessionStorage.setItem(SESSION_KEY, 'true')
      setAuthenticated(true)
      return true
    }
    return false
  }, [])

  const logout = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY)
    setAuthenticated(false)
  }, [])

  return { authenticated, login, logout }
}
