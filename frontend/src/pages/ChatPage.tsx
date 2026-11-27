import { useTranslation } from 'react-i18next'
import { ChatList, ClearButton, MiraAvatar } from '../features/mira/Chat'

export default function ChatPage() {
  const { t } = useTranslation()
  return (
    <div>
      <div className="mb-5 flex items-center gap-3 px-1">
        <MiraAvatar size={52} />
        <h1 className="flex-1 text-[28px] font-extrabold">{t('chat.pageTitle')}</h1>
        <ClearButton />
      </div>
      <ChatList onNavigate={() => undefined} />
    </div>
  )
}
