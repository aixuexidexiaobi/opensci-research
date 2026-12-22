export async function post<T>(path: string, data: object = {}): Promise<T> {
  const response = await fetch('/api/' + path, {
    method: 'POST', headers: {'X-OpenSci': 'web', 'Content-Type': data instanceof File ? (data.type || 'application/octet-stream') : 'application/json'},
    body: data instanceof File ? data : JSON.stringify(data),
  }).catch(() => {throw Error('未连接到本地服务，请重新启动 OpenSci Research。')})
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw Error(typeof error.detail === 'string' ? error.detail : '请求未完成，请检查输入后重试。')
  }
  return response.json()
}
