<template>
  <div class="rail flex h-full flex-col bg-rail pt-[env(safe-area-inset-top)] text-rail-ink">
    <div class="flex h-16 flex-none items-center justify-between pl-5 pr-2">
      <p class="flex items-center gap-2.5 font-display text-[1.0625rem] font-semibold tracking-[-0.01em]"><BrandMark /> Scheme Assistant</p>
      <button type="button" class="icon-button press text-rail-soft hover:bg-rail-hover hover:text-rail-ink lg:hidden" aria-label="Close chat list" @click="$emit('close')">
        <Icon name="close" />
      </button>
    </div>

    <div class="px-3 pb-5">
      <button type="button" class="press flex h-11 w-full items-center gap-2.5 rounded-xl border border-rail-line bg-rail-hover px-3 font-medium hover:bg-rail-active"
        @click="$emit('new')">
        <Icon name="plus" class="text-accent" /> New chat
      </button>
    </div>

    <p class="px-6 pb-2 text-xs font-medium text-rail-soft" aria-hidden="true">Your chats</p>
    <nav class="scroller flex-1 overflow-y-auto px-3 pb-4" aria-label="Chats">
      <ul class="space-y-0.5">
        <li v-for="chat in chats" :key="chat.id">
          <RenameInput v-if="renamingId === chat.id" :title="chat.name"
            @save="$emit('rename', chat.id, $event)" @cancel="$emit('rename-end')" />
          <div v-else class="group flex items-center rounded-xl transition-colors duration-150"
            :class="chat.id === activeId ? 'bg-rail-active text-rail-ink' : 'text-rail-soft hover:bg-rail-hover hover:text-rail-ink'">
            <button type="button" class="h-10 min-w-0 flex-1 truncate rounded-xl px-3 text-left text-sm [@media(pointer:coarse)]:h-12" :title="chat.name"
              :class="{ 'font-medium': chat.id === activeId }" :aria-current="chat.id === activeId ? 'true' : undefined"
              @click="$emit('select', chat.id)" @dblclick="$emit('rename-start', chat.id)">
              {{ chat.name }}
            </button>
            <!-- Shown for the open chat, for others on hover or keyboard focus, and always on touch screens. -->
            <div class="flex flex-none pr-1 [@media(hover:none)]:not-sr-only"
              :class="{ 'sr-only group-hover:not-sr-only group-focus-within:not-sr-only': chat.id !== activeId }">
              <button type="button" class="row-button press text-rail-soft hover:text-rail-ink" :aria-label="`Rename ${chat.name}`" title="Rename"
                @click="$emit('rename-start', chat.id)">
                <Icon name="pencil" class="!h-4 !w-4" />
              </button>
              <button type="button" class="row-button press text-rail-soft hover:text-[#ffb1a8]" :aria-label="`Delete ${chat.name}`" title="Delete"
                @click="$emit('delete', chat.id)">
                <Icon name="trash" class="!h-4 !w-4" />
              </button>
            </div>
          </div>
        </li>
      </ul>
    </nav>

    <div class="border-t border-rail-line px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
      <div class="mb-3 sm:hidden"><slot /></div>
      <p class="px-3 text-xs leading-relaxed text-rail-soft">
        <span class="font-medium tabular-nums text-rail-ink">{{ SCHEME_COUNT.toLocaleString('en-IN') }} schemes</span><br />Collected in {{ COLLECTED }}
      </p>
    </div>
  </div>
</template>

<script setup>
import BrandMark from './BrandMark.vue'
import Icon from './Icon.vue'
import RenameInput from './RenameInput.vue'
import { COLLECTED, SCHEME_COUNT } from '../dataset'

defineProps({ chats: Array, activeId: Number, renamingId: Number })
defineEmits(['new', 'select', 'delete', 'close', 'rename', 'rename-start', 'rename-end'])
</script>
