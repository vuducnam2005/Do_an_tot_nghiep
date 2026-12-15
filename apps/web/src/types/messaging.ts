export type ConversationType =
  | "DIRECT"
  | "STORE_GROUP"
  | "EXEC_GROUP"
  | "WORK_THREAD"
  | "ANNOUNCEMENT";

export type MemberRole = "OWNER" | "ADMIN" | "MEMBER" | "READ_ONLY";

export type MessageType =
  | "TEXT"
  | "MEDIA"
  | "BUSINESS_CARD"
  | "SYSTEM_EVENT"
  | "ANNOUNCEMENT";

export type WorkEntityType =
  | "BRANCH_REQUEST"
  | "DAILY_CLOSING"
  | "INVENTORY_ITEM"
  | "REPORT"
  | "TASK";

export type BusinessCardType =
  | "PRODUCT"
  | "INVENTORY_LOT"
  | "BRANCH_REQUEST"
  | "DAILY_CLOSING"
  | "REPORT_EXPORT"
  | "ALERT_TASK";

export type AttachmentFileKind = "IMAGE" | "PDF" | "SPREADSHEET" | "DOCUMENT";
export type DeliveryState = "SAVED" | "DELIVERED" | "READ";
export type MessagingAiMode =
  | "SUMMARIZE"
  | "EXTRACT_TASKS"
  | "DRAFT_REPLY"
  | "EXPLAIN_CARD";

export interface MessagingPolicyResponse {
  max_file_bytes: number;
  max_files_per_send: number;
  max_total_bytes_per_send: number;
  allowed_extensions: string[];
  edit_window_minutes: number;
  recall_window_hours: number;
  presence_online_timeout_seconds: number;
  typing_timeout_seconds: number;
  new_member_history_policy: "FROM_JOIN_TIME";
  antivirus_scanning_enabled: boolean;
  end_to_end_encrypted: boolean;
  protection_summary_vi: string;
}

export interface DirectoryUserItem {
  user_id: number;
  username: string;
  display_name: string;
  role: string;
  role_label_vi: string;
  location_access_mode: string;
  location_ids: string[];
  location_names: string[];
  is_online: boolean;
  last_seen_at: string | null;
}

export interface DirectoryListResponse {
  items: DirectoryUserItem[];
  can_broadcast: boolean;
  can_manage_groups: boolean;
}

export interface ParticipantItem {
  user_id: number;
  username: string;
  display_name: string;
  role: string;
  member_role: MemberRole;
  is_active: boolean;
  is_online: boolean;
  last_seen_at: string | null;
  is_typing: boolean;
  last_read_seq: number;
  last_delivered_seq: number;
  announcement_ack_seq: number;
  announcement_ack_at: string | null;
  location_names: string[];
}

export interface AttachmentItem {
  attachment_id: string;
  original_filename: string;
  detected_mime: string;
  file_kind: AttachmentFileKind;
  size_bytes: number;
  image_width: number | null;
  image_height: number | null;
  has_thumbnail: boolean;
  download_url: string;
  thumbnail_url: string | null;
  uploaded_by_display_name: string | null;
  created_at: string;
}

export interface BusinessCardMetricPair {
  label: string;
  value: string;
}

export interface BusinessCardSummary {
  card_type: BusinessCardType;
  entity_id: string;
  title: string;
  subtitle: string | null;
  status_label_vi: string | null;
  status_tone: "neutral" | "success" | "warning" | "danger" | "info";
  location_name: string | null;
  metrics_preview: BusinessCardMetricPair[];
  target_href: string | null;
  access_status: "ACCESSIBLE" | "PERMISSION_DENIED" | "NOT_FOUND";
  cost_visibility: "VISIBLE" | "RESTRICTED";
}

export interface ReactionSummaryItem {
  emoji: string;
  count: number;
  reacted_by_me: boolean;
  reactor_names: string[];
}

export interface ReplyPreviewItem {
  message_id: string;
  seq: number;
  sender_display_name: string;
  body_excerpt: string;
  is_recalled: boolean;
  has_attachments: boolean;
}

export interface MessageItem {
  message_id: string;
  conversation_id: string;
  seq: number;
  sender_user_id: number | null;
  sender_username: string | null;
  sender_display_name: string;
  sender_role: string | null;
  message_type: MessageType;
  body_text: string | null;
  client_message_id: string | null;
  reply_to: ReplyPreviewItem | null;
  forwarded_from_message_id: string | null;
  mentions: number[];
  attachments: AttachmentItem[];
  business_card: BusinessCardSummary | null;
  reactions: ReactionSummaryItem[];
  is_pinned: boolean;
  is_edited: boolean;
  edited_at: string | null;
  is_recalled: boolean;
  recalled_at: string | null;
  can_edit: boolean;
  can_recall: boolean;
  delivery_state: DeliveryState;
  read_by_count: number;
  created_at: string;
  /** Client-only optimistic state while sending or retrying */
  local_status?: "SENDING" | "FAILED";
  local_error?: string;
}

export interface ConversationSummaryItem {
  conversation_id: string;
  conversation_type: ConversationType;
  title: string;
  subtitle: string | null;
  description: string | null;
  location_id: string | null;
  location_name: string | null;
  work_entity_type: WorkEntityType | null;
  work_entity_id: string | null;
  work_entity_href: string | null;
  last_seq: number;
  last_message_at: string | null;
  last_message_preview: string | null;
  unread_count: number;
  is_pinned: boolean;
  is_muted: boolean;
  my_member_role: MemberRole;
  can_send: boolean;
  can_manage_members: boolean;
  requires_announcement_ack: boolean;
  my_announcement_acked: boolean;
  announcement_acked_count: number;
  announcement_total_recipients: number;
  participant_count: number;
  peer_user_id: number | null;
  peer_online: boolean;
  peer_last_seen_at: string | null;
  typing_display_names: string[];
  participants: ParticipantItem[];
}

export interface ConversationListResponse {
  items: ConversationSummaryItem[];
  total_unread_messages: number;
  unread_conversations_count: number;
  unacked_announcements_count: number;
  latest_event_id: number;
}

export interface MessageListResponse {
  conversation: ConversationSummaryItem;
  items: MessageItem[];
  pinned_messages: MessageItem[];
  has_more_older: boolean;
  oldest_seq: number | null;
  newest_seq: number | null;
  latest_event_id: number;
}

export interface ConversationMediaResponse {
  images: AttachmentItem[];
  files: AttachmentItem[];
  business_cards: MessageItem[];
}

export interface CreateWorkFromMessagePayload {
  action_type: "CREATE_TASK" | "CREATE_BRANCH_REQUEST";
  title: string;
  description_vi?: string | null;
  location_id?: string | null;
  priority?: "LOW" | "MEDIUM" | "HIGH" | "URGENT";
  due_date?: string | null;
  assignee_user_id?: number | null;
  request_type?:
    | "REPLENISHMENT_REQUEST"
    | "STOCK_TRANSFER_REQUEST"
    | "EXPIRY_DAMAGE_HANDLING";
  product_id?: string | null;
  requested_quantity?: number | null;
}

export interface CreateWorkFromMessageResponse {
  action_type: "CREATE_TASK" | "CREATE_BRANCH_REQUEST";
  created_id: string;
  target_href: string;
  summary_vi: string;
  system_message: MessageItem;
}

export interface MessagingAiAssistResponse {
  mode: MessagingAiMode;
  is_ai_generated: boolean;
  ai_label_vi: string;
  summary_vi: string;
  items_vi: string[];
  draft_text_vi: string | null;
  limitations_vi: string[];
  cited_message_seqs: number[];
  provider_status: "LLM_GENERATED" | "FALLBACK_LOCAL_SUMMARY";
}
