import { useTranslation } from 'react-i18next'
import { ChatList, ClearButton, AntoniaAvatar } from '../features/antonia/Chat'

export default function ChatPage() {
  const { t } = useTranslation()
  return (
    <div>
      <div className="mb-5 flex items-center gap-3 px-1">
        <AntoniaAvatar size={42} />
        <h1 data-testid="chat-page-title" className="font-display flex-1 text-[30px] font-semibold leading-tight">{t('chat.pageTitle')}</h1>
        <ClearButton />
      </div>
      <ChatList onNavigate={() => undefined} />
    </div>
  )
}
