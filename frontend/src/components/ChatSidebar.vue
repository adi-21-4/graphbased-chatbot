<template>
  <aside class="flex h-full flex-col border-r border-line bg-shell pt-[env(safe-area-inset-top)] text-ink">
    <div class="flex items-center justify-between py-4 pl-5 pr-3">
      <p class="text-xl font-bold leading-none">Scheme Assistant</p>
      <button type="button" class="icon-button press hover:bg-shell-deep md:hidden" aria-label="Close chat list"
        @click="$emit('close')">
        <Icon name="close" />
      </button>
    </div>

    <div class="px-3 pb-4">
      <button type="button"
        class="press flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-action font-bold text-on-action hover:bg-action-deep"
        @click="$emit('new')">
        <Icon name="plus" /> New chat
      </button>
    </div>

    <nav class="scroller flex-1 overflow-y-auto px-3 pb-[max(1rem,env(safe-area-inset-bottom))]" aria-label="Chats">
      <ul class="space-y-1">
        <li v-for="chat in chats" :key="chat.id">
          <RenameInput v-if="renamingId === chat.id" :title="chat.name"
            @save="$emit('rename', chat.id, $event)" @cancel="$emit('rename-end')" />
          <div v-else class="group flex items-center rounded-lg"
            :class="chat.id === activeId ? 'bg-tint' : 'hover:bg-shell-deep'">
            <button type="button" class="h-11 min-w-0 flex-1 truncate pl-3 text-left" :title="chat.name"
              :class="{ 'font-bold': chat.id === activeId }"
              :aria-current="chat.id === activeId ? 'true' : undefined"
              @click="$emit('select', chat.id)" @dblclick="$emit('rename-start', chat.id)">
              {{ chat.name }}
            </button>
            <!-- Shown for the open chat, and for others on hover or keyboard focus. -->
            <div class="flex flex-none" :class="{ 'sr-only group-hover:not-sr-only group-focus-within:not-sr-only': chat.id !== activeId }">
              <button type="button" class="press flex h-11 w-9 items-center justify-center rounded-lg text-soft hover:text-ink [@media(pointer:coarse)]:w-11"
                :aria-label="`Rename ${chat.name}`" title="Rename" @click="$emit('rename-start', chat.id)">
                <Icon name="pencil" class="!h-4 !w-4" />
              </button>
              <button type="button" class="press flex h-11 w-9 items-center justify-center rounded-lg text-soft hover:text-ink [@media(pointer:coarse)]:w-11"
                :aria-label="`Delete ${chat.name}`" title="Delete" @click="$emit('delete', chat.id)">
                <Icon name="trash" class="!h-4 !w-4" />
              </button>
            </div>
          </div>
        </li>
      </ul>
    </nav>
  </aside>
</template>

<script setup>
import Icon from './Icon.vue'
import RenameInput from './RenameInput.vue'

defineProps({ chats: Array, activeId: Number, renamingId: Number })
defineEmits(['new', 'select', 'delete', 'close', 'rename', 'rename-start', 'rename-end'])
</script>
