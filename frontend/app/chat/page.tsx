'use client'

import { useState, useRef, useEffect } from 'react'
import { Send, Loader2, FileText, MessageSquare, Plus, Trash2 } from 'lucide-react'
import { chatApi } from '@/lib/api'
import ReactMarkdown from 'react-markdown'

interface Message {
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
}

interface Session {
  session_id: string
  created_at: string
  updated_at: string
  message_count: number
}

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [sessionId, setSessionId] = useState<string>()
  const [sessions, setSessions] = useState<Session[]>([])
  const [showSidebar, setShowSidebar] = useState(true)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const [streamingMessage, setStreamingMessage] = useState('')

  useEffect(() => {
    loadSessions()
  }, [])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingMessage])

  const loadSessions = async () => {
    try {
      const response = await chatApi.getSessions()
      setSessions(response.sessions || [])
    } catch (error) {
      console.error('Failed to load sessions:', error)
    }
  }

  const loadSessionMessages = async (session_id: string) => {
    try {
      const response = await chatApi.getSessionMessages(session_id)
      const loadedMessages = response.messages
        .filter((msg: any) => msg.role === 'user' || msg.role === 'assistant')
        .map((msg: any) => ({
          role: msg.role,
          content: msg.content,
          timestamp: new Date(msg.timestamp || Date.now())
        }))
      setMessages(loadedMessages)
      setSessionId(session_id)
    } catch (error) {
      console.error('Failed to load session messages:', error)
    }
  }

  const createNewChat = () => {
    setMessages([])
    setSessionId(undefined)
    setStreamingMessage('')
  }

  const deleteSession = async (session_id: string) => {
    if (!confirm('Delete this conversation?')) return

    try {
      await chatApi.deleteSession(session_id)
      loadSessions()
      if (sessionId === session_id) {
        createNewChat()
      }
    } catch (error) {
      console.error('Failed to delete session:', error)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || loading) return

    const userMessage: Message = {
      role: 'user',
      content: input,
      timestamp: new Date()
    }

    setMessages(prev => [...prev, userMessage])
    setInput('')
    setLoading(true)
    setStreamingMessage('')

    try {
      await chatApi.streamQuery(
        userMessage.content,
        (chunk) => {
          setStreamingMessage(prev => prev + chunk)
        },
        (fullResponse, newSessionId) => {
          const assistantMessage: Message = {
            role: 'assistant',
            content: fullResponse,
            timestamp: new Date()
          }
          setMessages(prev => [...prev, assistantMessage])
          setStreamingMessage('')
          setLoading(false)

          if (newSessionId && newSessionId !== sessionId) {
            setSessionId(newSessionId)
            loadSessions()
          }
        },
        (error) => {
          const errorMessage: Message = {
            role: 'assistant',
            content: `Sorry, I encountered an error: ${error}`,
            timestamp: new Date()
          }
          setMessages(prev => [...prev, errorMessage])
          setStreamingMessage('')
          setLoading(false)
        },
        undefined,
        sessionId
      )
    } catch (error: any) {
      const errorMessage: Message = {
        role: 'assistant',
        content: `Sorry, I encountered an error: ${error.message}`,
        timestamp: new Date()
      }
      setMessages(prev => [...prev, errorMessage])
      setStreamingMessage('')
      setLoading(false)
    }
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] gap-4">
      {/* Sidebar - Sessions List */}
      {showSidebar && (
        <div className="w-64 bg-white rounded-lg shadow-md flex flex-col">
          <div className="p-4 border-b">
            <button
              onClick={createNewChat}
              className="w-full flex items-center justify-center space-x-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition"
            >
              <Plus className="w-4 h-4" />
              <span>New Chat</span>
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-2">
            <h3 className="px-2 py-1 text-xs font-semibold text-gray-500 uppercase">
              Recent Conversations
            </h3>
            <div className="space-y-1 mt-2">
              {sessions.map((session) => (
                <div
                  key={session.session_id}
                  className={`group flex items-center justify-between px-3 py-2 rounded-lg cursor-pointer transition ${
                    sessionId === session.session_id
                      ? 'bg-blue-50 text-blue-700'
                      : 'hover:bg-gray-50'
                  }`}
                  onClick={() => loadSessionMessages(session.session_id)}
                >
                  <div className="flex items-center space-x-2 flex-1 min-w-0">
                    <MessageSquare className="w-4 h-4 flex-shrink-0" />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium truncate">
                        {session.session_id.slice(0, 8)}...
                      </p>
                      <p className="text-xs text-gray-500">
                        {session.message_count} messages
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      deleteSession(session.session_id)
                    }}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:bg-red-100 rounded transition"
                  >
                    <Trash2 className="w-4 h-4 text-red-600" />
                  </button>
                </div>
              ))}

              {sessions.length === 0 && (
                <p className="text-sm text-gray-500 text-center py-4">
                  No conversations yet
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <div className="mb-4">
          <h1 className="text-4xl font-bold mb-2">Fund Analysis Chat</h1>
          <p className="text-gray-600">
            Ask questions about fund performance, metrics, and transactions
          </p>
        </div>

        <div className="bg-white rounded-lg shadow-md flex flex-col flex-1 min-h-0">
          {/* Messages Area */}
          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            {messages.length === 0 && !streamingMessage && (
              <div className="text-center py-12">
                <div className="text-gray-400 mb-4">
                  <FileText className="w-16 h-16 mx-auto" />
                </div>
                <h3 className="text-lg font-medium text-gray-900 mb-2">
                  Start a conversation
                </h3>
                <p className="text-gray-600 mb-6">
                  Try asking questions like:
                </p>
                <div className="space-y-2 max-w-md mx-auto">
                  <SampleQuestion
                    question="What is the current DPI?"
                    onClick={() => setInput("What is the current DPI?")}
                  />
                  <SampleQuestion
                    question="Calculate the IRR for this fund"
                    onClick={() => setInput("Calculate the IRR for this fund")}
                  />
                  <SampleQuestion
                    question="What does Paid-In Capital mean?"
                    onClick={() => setInput("What does Paid-In Capital mean?")}
                  />
                </div>
              </div>
            )}

            {messages.map((message, index) => (
              <MessageBubble key={index} message={message} />
            ))}

            {/* Streaming message */}
            {streamingMessage && (
              <div className="flex justify-start">
                <div className="max-w-3xl mr-12">
                  <div className="rounded-lg p-4 bg-gray-100 text-gray-900">
                    <div className="prose prose-sm max-w-none">
                      <ReactMarkdown>
                        {streamingMessage}
                      </ReactMarkdown>
                    </div>
                    <div className="flex items-center space-x-1 mt-2">
                      <div className="w-2 h-2 bg-blue-600 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                      <div className="w-2 h-2 bg-blue-600 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                      <div className="w-2 h-2 bg-blue-600 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </div>
                  </div>
                </div>
              </div>
            )}

            {loading && !streamingMessage && (
              <div className="flex items-center space-x-2 text-gray-500">
                <Loader2 className="w-5 h-5 animate-spin" />
                <span>Thinking...</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Area */}
          <div className="border-t p-4">
            <form onSubmit={handleSubmit} className="flex space-x-2">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask a question about the fund..."
                className="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                disabled={loading}
              />
              <button
                type="submit"
                disabled={loading || !input.trim()}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center space-x-2"
              >
                <Send className="w-4 h-4" />
                <span>Send</span>
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === 'user'

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-3xl ${isUser ? 'ml-12' : 'mr-12'}`}>
        <div
          className={`rounded-lg p-4 ${
            isUser
              ? 'bg-blue-600 text-white'
              : 'bg-gray-100 text-gray-900'
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="prose prose-sm max-w-none prose-headings:text-gray-900 prose-p:text-gray-800 prose-strong:text-gray-900 prose-code:text-gray-900 prose-pre:bg-gray-800">
              <ReactMarkdown>
                {message.content}
              </ReactMarkdown>
            </div>
          )}
        </div>

        <p className="text-xs text-gray-500 mt-2">
          {message.timestamp.toLocaleTimeString()}
        </p>
      </div>
    </div>
  )
}

function SampleQuestion({ question, onClick }: { question: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="w-full text-left px-4 py-2 bg-gray-50 hover:bg-gray-100 rounded-lg text-sm text-gray-700 transition"
    >
      &quot;{question}&quot;
    </button>
  )
}
