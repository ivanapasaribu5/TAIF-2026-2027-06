@extends('master')

@section('title')
  <title>DiTenun WebApp - DYO Dashboard</title>
@endsection

@section('content')
@if (session('token'))
    <input id="token" type="hidden" data-token={{ session('token') }}>
@endif
<div class="d-flex">
  @include('layout.sidebar')
  
  <div id="page-wrapper" class="gray-bg">
    @include('layout.nav')
    <div class="row wrapper border-bottom white-bg page-heading">
        <div class="col-lg-9">
            <h2>DYO Dashboard</h2>
            <ol class="breadcrumb">
            <li class="breadcrumb-item">
                <a href="{{ route('admin.index') }}">Admin Dashboard</a>
            </li>
            <li class="breadcrumb-item active">
                <strong>DYO Dashboard</strong>
            </li>
            </ol>
        </div>
    </div>
    <div class="wrapper wrapper-content animated fadeInRight">
      <div class="row justify-content-center">
        <div class="ibox w-100">
          <div class="ibox-title">
            <h5>Design Your Own - List</h5>
          </div>
          <div class="ibox-content">
            <table class="table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Unique Code</th>
                  <th>Preview</th>
                  <th>Email</th>
                  <th>Downloads</th>
                  <th>Date Added</th>
                  <th>Action</th>
                </tr>
              </thead>
              @php
                $i = 0;    
              @endphp
              <tbody>
                @foreach ($data as $item)
                @php
                    $i++;
                @endphp
                <tr>
                  <td>{{ $i }}</td>
                  <td>{{ $item->code }}</td>
                  <td>
                    <div class="d-flex justify-content-center align-items-center">
                      <a href="{{ \Storage::disk('public')->url($item->img_preview) }}" title="{{ $item->code }}" data-gallery="">
                        <img style="max-height: 100px" src="{{ \Storage::disk('public')->url($item->img_preview) }}">
                      </a>
                    </div>
                  </td>
                  <td>{{ $item->email }}</td>
                  <td>{{ $item->dl_count }}</td>
                  <td>{{ $item->created_at }}</td>
                  <td><a href="{{ route('admin.dyo.download', ['code' => $item->code]) }}">Download File</a></td>
                </tr>
                @endforeach
              </tbody>
            </table>
            <div class="d-flex justify-content-center">
              {!! $data->links() !!}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
@endsection

@section('script')
    
@endsection