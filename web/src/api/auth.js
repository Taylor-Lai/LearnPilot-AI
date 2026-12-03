import request from './request'
import { userStore } from '../stores/userStore'
import {
  clearAuthSession,
  getStoredUserInfo,
  normalizeUserInfo,
  parseAuthResponse,
  saveAuthSession,
} from '../utils/user'

function getData(res) {
  return res?.data || res || {}
}

function persistUserInfo(userSource) {
  const token = localStorage.getItem('token')
  const userInfo = normalizeUserInfo(userSource)
  localStorage.setItem('userInfo', JSON.stringify(userInfo))
  window.dispatchEvent(new Event('userInfoUpdated'))
  if (token) {
    userStore.updateUserInfo({ ...userInfo, token })
  }
  return userInfo
}

export async function login({ email, password }) {
  const res = await request({
    url: '/api/auth/login',
    method: 'POST',
    data: { email, password },
  })

  const { token, user, raw } = parseAuthResponse(res)

  if (!token) {
    throw new Error('登录失败：后端未返回 token')
  }

  const userInfo = saveAuthSession(token, user)
  userStore.updateUserInfo({ ...userInfo, token })

  return { ...raw, access_token: token, user: userInfo }
}

export async function register({ username, email, password }) {
  const res = await request({
    url: '/api/auth/register',
    method: 'POST',
    data: { username, email, password },
  })

  const { token, user, raw } = parseAuthResponse(res)
  if (token) {
    const userInfo = saveAuthSession(token, user)
    return { ...raw, access_token: token, user: userInfo }
  }

  return getData(res)
}

let pendingRead
let profileRevision = 0

export function getUserInfo() {
  const token = localStorage.getItem('token')
  if (pendingRead?.token === token) return pendingRead.promise
  const revision = profileRevision
  const promise = request({ url: '/api/user/info', method: 'GET' })
    .then((res) => {
      const account = getData(res)
      if (localStorage.getItem('token') !== token) return account
      if (revision !== profileRevision) return getStoredUserInfo() || account
      return persistUserInfo(account)
    })
    .finally(() => {
      if (pendingRead?.promise === promise) pendingRead = undefined
    })
  pendingRead = { token, promise }
  return promise
}

export async function updateUserInfo({ nickname, gender, phone, avatar }) {
  const token = localStorage.getItem('token')
  const res = await request({
    url: '/api/user/info',
    method: 'PUT',
    data: { nickname, gender, phone, avatar },
  })
  const data = getData(res)
  if (localStorage.getItem('token') !== token) return data
  profileRevision++
  return persistUserInfo({ ...getStoredUserInfo(), nickname, gender, phone, avatar, ...data })
}

export function logout() {
  clearAuthSession()
  userStore.updateUserInfo(null)
}
